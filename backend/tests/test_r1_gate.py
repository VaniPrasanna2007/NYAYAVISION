import hashlib
from pathlib import Path
import cv2
import numpy as np
import pytest
from fastapi import HTTPException

from app.services.preprocessing_service import preprocess_package_image
from app.services.storage_service import validate_and_inspect_upload
from app.services.r1_metrics import FIELDS, summarize
from eval.evaluate_r1_accuracy import _match_field


def encode(img):
    return cv2.imencode(".png", img)[1].tobytes()


@pytest.mark.parametrize("size", [(188,250),(300,600),(600,300),(800,1200),(1920,1080),(80,500),(120,120)])
def test_dimensions(size):
    w,h = size
    img = np.full((h,w,3), 230, np.uint8)
    for y in range(25,h,35):
        cv2.putText(img, "MRP 20", (4,y), 0, .55, (0,0,0), 1)
    data = encode(img)
    assert validate_and_inspect_upload(data, "pack.png")[3:5] == size
    q = preprocess_package_image(data)[2]
    assert not q.retake_required, q.retake_reason
    assert (q.original_width_px,q.original_height_px) == size


def test_blur_and_exposure():
    f = Path(__file__).resolve().parents[2] / "frontend/public/sample-batch/sample-02-haldiram/back.jpg"
    native = cv2.imread(str(f))
    assert native is not None
    for sigma, blocked in [(0,False),(1,False),(9,True)]:
        img = cv2.GaussianBlur(native,(0,0),sigma) if sigma else native
        assert preprocess_package_image(encode(img))[2].retake_required == blocked
    for size,value in [((8,12),130),((300,600),10),((400,300),255)]:
        img = np.full(size,value,np.uint8)
        assert preprocess_package_image(encode(img))[2].retake_required
    angle = np.full((500,500),225,np.uint8)
    for y in range(20,220,20):
        cv2.line(angle,(20,y),(420,y+270),10,3)
    assert preprocess_package_image(encode(angle))[2].retake_required


def test_private_snack_when_available():
    folder = Path(__file__).resolve().parents[1] / "storage/inspections"
    for f in folder.glob("*/raw/*.png"):
        data = f.read_bytes()
        if hashlib.sha256(data).hexdigest() == "399f88f84ecfc0f420d4f8b42a8af9afa196488a57aec8618291eefc1554c42d":
            validate_and_inspect_upload(data, "snack.png")
            assert preprocess_package_image(data)[2].retake_required
            return
    pytest.skip("Private blur fixture absent")


@pytest.mark.parametrize("data", [b"invalid", b"x"*(15*1024*1024+1)],ids=["corrupt","oversize"])
def test_invalid(data):
    with pytest.raises(HTTPException):
        validate_and_inspect_upload(data, "label.jpg")


def test_strict_fields():
    assert _match_field("product_name","ALOO BHUJIA","BHUJIA ALOO")
    assert not _match_field("product_name","ORIGINAL BISCUITS","BISCUITS")
    assert not _match_field("consumer_care_phone","1800224020","1800224024")
    assert not _match_field("net_quantity","20 g","20 kg")
    assert not _match_field("mrp","INR 200","INR 20")
    assert not _match_field("mrp","INR 200","")


def test_acceptance_and_denominator():
    products, results = [], []
    for i in range(50):
        products.append(dict(product_id=i, images=[dict(image_id=i,sha256=str(i),genuine_verified=True,
            permission_license="test",image_source="test")], independent_review="VERIFIED",reviewer_id="test",
            annotation_sources_for_review={k:[i] for k in FIELDS},
            field_metadata={k:dict(status="NOT_APPLICABLE", language="English") for k in FIELDS[2:]},
            ground_truth={"mrp":"20","product_name":"Rice"}))
        results.append(dict(product_id=i, images_evaluated=1, mean_ocr_confidence=100, field_checks={
            "mrp":dict(expected="20",predicted="20",matched=True),
            "product_name":dict(expected="Rice",predicted="Rice" if i<35 else "Wrong" if i<49 else None,matched=i<35)}))
    def score():
        return summarize(dict(products=products), results)
    r = score()
    assert r["status"] == "PASS" and r["accuracy"] == 85
    assert r["total"] == 100 and r["missed"] == 1 and r["incorrect"] == 14
    assert r["fields"]["product_name"]["accuracy"] == 70
    assert r["excluded"]["NOT_APPLICABLE"] == 250
    results[0]["field_checks"]["mrp"].update(predicted="2",matched=False)
    assert score()["status"] == "FAIL"
    products[-1]["images"][0]["sha256"] = "0"
    assert score()["photos"] == 49 and score()["status"] == "BLOCKED"
    products[-1]["images"][0]["sha256"] = "49"
    products[0]["ground_truth"].pop("mrp")
    assert score()["incomplete"] == 1 and score()["status"] == "BLOCKED"


def test_block_before_ocr_and_keep_other_side(monkeypatch):
    import asyncio
    from types import SimpleNamespace
    from app.services import ocr_service
    from app.schemas.inspection import PackageSide
    from app.services.ocr_pipeline_service import run_ocr_and_extraction
    from app.services import inspection_service
    q = preprocess_package_image(encode(np.zeros((250,188), np.uint8)))[2]
    rec = SimpleNamespace(quality=q, image_id="test-id", side=PackageSide.BACK, sha256="a"*64)
    def forbidden(*args):
        pytest.fail("Unclear side entered OCR")
    monkeypatch.setattr(ocr_service.paddle_bridge, "predict", forbidden)
    with pytest.raises(HTTPException) as error:
        ocr_service.extract_ocr_for_image(rec)
    assert error.value.detail["status"] == "RETAKE_REQUIRED"
    assert error.value.detail["side"] == "back"
    async def scan(*args):
        return SimpleNamespace(images=[rec])
    monkeypatch.setattr(inspection_service, "get_inspection_by_scan_id", scan)
    with pytest.raises(HTTPException) as blocked:
        asyncio.run(run_ocr_and_extraction(None,"id","tester"))
    assert blocked.value.detail["images"][0]["image_id"] == "test-id"


def test_gemini_timeout_and_high_confidence(monkeypatch):
    import httpx
    from types import SimpleNamespace
    from app.services import visual_review as review
    monkeypatch.setattr(review.settings,"R1_GEMINI_ENABLED",True)
    monkeypatch.setattr(review.settings,"GEMINI_API_KEY","fake")
    calls = []
    def timeout(*args, **kwargs):
        calls.append(kwargs["timeout"])
        assert "inlineData" in kwargs["json"]["contents"][0]["parts"][1]
        raise httpx.ReadTimeout("timeout")
    monkeypatch.setattr(httpx,"post",timeout)
    image = np.ones((80,120,3),np.uint8)
    line = SimpleNamespace(confidence=94,text="MRP Rs",bbox=[1,2,40,34])
    assert review.review(image,[line]) == [] and not calls
    line.confidence=44
    assert review.review(image,[line]) == [] and calls==[2.]


def test_flavour_stack_and_contact_number_regressions():
    from app.services.declaration_service import consolidate_declarations_across_sides
    from app.schemas.inspection import PackageSide
    from tests.test_production_quality_upgrade import _make_img, _make_ocr
    side = PackageSide.FRONT
    label = _make_ocr("R1-IMG-29",side,[
        ("Lay's",98.42,[370,431,809,775]),
        ("HOT'",76.88,[317,763,491,906]),
        ("STYLE",94.72,[608,765,849,939]),
        ("CHIPS",65.17,[448,824,644,944]),
        ("ASIAN FIERY CHILLI",73.17,[416,910,711,1006]),
        ("FLAVOUR",99.93,[515,991,585,1030])])
    fields=consolidate_declarations_across_sides([label],[_make_img("R1-IMG-29",side)])
    assert fields["product_name"].normalized_value=="LAYS ASIAN FIERY CHILLI"
    side = PackageSide.BACK
    truncated = _make_ocr("phone",side,[("Customer Care: 1800-12-0",78,[10,10,80,20])])
    phone=consolidate_declarations_across_sides([truncated],[_make_img("phone",side)])
    assert not phone["consumer_care"].meta.get("phone")


def test_original_contact_rows(monkeypatch):
    from app.services import storage_service
    from app.services.declaration_service import consolidate_declarations_across_sides
    from app.schemas.inspection import PackageSide
    from tests.test_production_quality_upgrade import _make_img, _make_ocr
    import json
    root = Path(__file__).resolve().parents[2]
    products=json.loads((root/"backend/eval/r1_dataset_manifest.json").read_bytes())["products"]
    for pos, text, bbox, phone in [
        (11,"ONIACT:CUSTOMERCAREEXECUTIVE1800-12-0",[80,992,1616,1144],"1800-121-1007"),
        (31,"ORCALLUSAT180224020",[214,156,554,230],"1800224020")]:
        img=[im for p in products for im in p["images"]][pos-1]
        photo=root/img["rel_path"]
        if not photo.exists():
            pytest.skip("Internal photo absent")
        monkeypatch.setattr(storage_service,"resolve_stored_path",lambda _:photo)
        side=PackageSide(img["side"])
        result=_make_ocr(img["image_id"],side,[(text,78,bbox)])
        result.lines[0].original_bbox=bbox
        decl=consolidate_declarations_across_sides([result],[_make_img(img["image_id"],side)])
        assert decl["consumer_care"].meta["phone"]==phone
        assert result.lines[0].text==text


def test_authorized_r1_snapshot():
    from fastapi.testclient import TestClient
    from types import SimpleNamespace
    from app.main import app
    from app.api.deps import get_current_user
    from app.schemas.auth import UserRole
    import json
    report = json.loads((Path(__file__).resolve().parents[1]/"eval/r1_eval_report.json").read_bytes())
    client=TestClient(app)
    try:
        for role in UserRole:
            app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(role=role)
            response=client.get("/api/v1/inspections/r1-summary")
            if role in (UserRole.VIEWER, UserRole.CONSUMER):
                assert response.status_code == 403
            else:
                assert response.status_code==200
                assert response.json()==report["summary"]
                assert "image_paths" not in response.text
    finally:
        app.dependency_overrides.pop(get_current_user,None)


def test_preprocessing_reuse_without_mutable_leaks(monkeypatch):
    from app.services import preprocessing_service as prep
    raw=encode(np.full((251,187),143,np.uint8))
    original=prep._prepare_uncached
    calls=[]
    def count(*args):
        calls.append(1)
        return original(*args)
    monkeypatch.setattr(prep,"_prepare_uncached",count)
    first=prep.preprocess_package_image(raw)
    first[2].warnings.append("unique-marker")
    second=prep.preprocess_package_image(raw)
    assert "unique-marker" not in second[2].warnings
    assert calls==[1]


def test_non_matching_dates_cannot_share_a_month():
    assert not _match_field("mfg_pack_date","02/06/2023","03/06/2023")
    assert _match_field("mfg_pack_date","02/06/2023","2023-06-02")

@pytest.mark.parametrize("rows,expected", [
    ([("Bisleri",99,[68,887,563,1121]),("PACKAGED DRINKING WATER",99,[548,873,593,1287])],
     "BISLERI PACKAGED DRINKING WATER"),
    ([("Parle-G",94,[898,1073,1644,1311]),("Original Gluco Biscuits",99,[1006,1243,1579,1365])],
     "PARLE-G ORIGINAL GLUCO BISCUITS"),
])
def test_adjacent_brand_title(rows,expected):
    from app.services.declaration_service import consolidate_declarations_across_sides
    from app.schemas.inspection import PackageSide
    from tests.test_production_quality_upgrade import _make_img, _make_ocr
    side = PackageSide.FRONT
    label = _make_ocr("front",side,rows)
    result = consolidate_declarations_across_sides([label],[_make_img("front",side)])
    assert result["product_name"].normalized_value == expected


def test_clipped_ink_glare_and_rotation():
    from app.services.quality_gate import issue
    label = np.full((400,600), 175, np.uint8)
    for y in range(32,390,35):
        cv2.putText(label, "NET 100 g      MRP Rs 52", (12,y), cv2.FONT_HERSHEY_SIMPLEX, 1, 5, 2)
    assert not issue(cv2.rotate(label, cv2.ROTATE_90_CLOCKWISE))
    cv2.circle(label, (300,200), 115, 255, -1)
    assert issue(label)[0] == "OVEREXPOSED"
    clipped = np.full_like(label,230)
    for y in range(10,390,30):
        cv2.line(clipped,(0,y),(599,y), 10, 3)
    assert issue(clipped)[0] == "INSUFFICIENT_EVIDENCE"


def test_timed_out_worker_never_returns_previous_image(monkeypatch):
    import queue
    from types import SimpleNamespace
    from app.services import paddle_bridge as bridge
    replies = queue.Queue()
    sent = []
    def send(data):
        sent.append(data)
        replies.put('{"rows":["new image"]}')
    process = SimpleNamespace(stdin=SimpleNamespace(write=send, flush=lambda: None), poll=lambda: None)
    monkeypatch.setattr(bridge, "worker", process)
    monkeypatch.setattr(bridge, "responses", replies, raising=False)
    monkeypatch.setattr(bridge, "available", lambda: True)
    monkeypatch.setattr(bridge, "late_since", bridge.time.monotonic())
    monkeypatch.setattr(bridge, "cooldown", 0)
    assert bridge.predict("busy") is None and not sent
    replies.put('{"rows":["previous image"]}')
    assert bridge.predict("next")["rows"] == ["new image"]
    assert len(sent) == 1


def test_panel_readers_keep_region_order_and_scale(monkeypatch):
    from app.services import ocr_service as service
    from app.schemas.inspection import PackageSide
    from tests.test_production_quality_upgrade import _make_ocr
    from threading import Barrier
    side = PackageSide.BACK
    anchor = _make_ocr("panel", side, [("MRP Rs 10",95,[50,150,250,210]),
                                       ("Net Weight",95,[50,800,250,860])])
    frame = np.zeros((1000,800,3),np.uint8)
    frame[500:] = 255
    barrier = Barrier(2)
    def read(crop, *args, **kwargs):
        barrier.wait(timeout=10)
        text = "MRP Rs 25" if crop[0,0,0] else "MRP Rs 15"
        rows = _make_ocr("panel", side, [(text,92,[24,24,240,96])]).lines
        return "test", text, rows, 92, 3
    monkeypatch.setattr(service, "_run_ocr_engine", read)
    lines, _ = service._rescue_statutory_panel_crops(frame, anchor.lines, "panel", side)
    assert [(row.text, row.bbox) for row in lines] == [
        ("MRP Rs 15",[10,60,100,90]), ("MRP Rs 25",[10,710,100,740])]


def test_original_slanted_title(monkeypatch):
    from app.services import price_review, storage_service
    from app.schemas.inspection import PackageSide
    from tests.test_production_quality_upgrade import _make_img, _make_ocr
    original = Path(__file__).resolve().parents[2]/"frontend/public/sample-batch/sample-05-mysore-sandal/front.jpg"
    monkeypatch.setattr(storage_service, "resolve_stored_path", lambda _: original)
    side = PackageSide.FRONT
    result = _make_ocr("title", side, [("Mysore",78.42,[164,385,999,888]),
                                      ("Soap",99.17,[445,881,965,1187])])
    for row in result.lines:
        row.original_bbox = row.bbox
    title = price_review.consolidate_declarations_across_sides([result],[_make_img("title",side)])["product_name"]
    assert title.normalized_value == "MYSORE SANDAL"
    assert title.meta["original_title"] == "MYSORE SOAP"
    assert title.r1_status.value == "MANUAL_CHECK"
    assert [row.text for row in result.lines] == ["Mysore", "Soap"]


def test_marketer_only_cannot_confirm_manufacturer():
    from app.services.declaration_service import consolidate_declarations_across_sides
    from app.schemas.inspection import PackageSide
    from tests.test_production_quality_upgrade import _make_img, _make_ocr
    side = PackageSide.BACK
    for prefix, review in [("Marketed by", True), ("Manufactured & Marketed by", False)]:
        result = _make_ocr("party", side, [(prefix + ": Example Foods Limited", 96, [10,20,600,80])])
        fields = consolidate_declarations_across_sides([result], [_make_img("party",side)])
        party = fields["manufacturer_name"]
        assert fields["marketed_by"].normalized_value
        assert party.normalized_value
        assert (party.r1_status.value == "MANUAL_CHECK") == review


def test_corrob_or_review_price():
    from app.services.price_review import consolidate_declarations_across_sides as extract
    from app.schemas.inspection import PackageSide as S
    from tests.test_production_quality_upgrade import _make_img, _make_ocr
    side = _make_ocr("side", S.SIDE, [("710/-",90,[415,354,563,439]),("250ml",99,[422,429,566,502])])
    for text, expected in [("250ml@(10/-","INR 10.00"),("100ml@(10/-","INR 710.00"),
                           ("250ml@(20/-","INR 710.00"),("offer 250ml@(10/-","INR 710.00")]:
        front = _make_ocr("front", S.FRONT, [(text,90,[706,603,996,673])])
        value = extract([front,side],[_make_img("front",S.FRONT),_make_img("side",S.SIDE)])["mrp"]
        assert value.normalized_value == expected
        assert value.r1_status.value == "MANUAL_CHECK"
        if expected == "INR 10.00":
            assert value.r1_status.value == "MANUAL_CHECK"
            assert value.meta["original_price_candidate"] == "INR 710.00"
            assert side.lines[0].text == "710/-"


@pytest.mark.parametrize("rows,expected", [
    ([("ACTI",94,[128,128,352,181]), ("POPCORN",99,[83,224,426,291]),
      ("KERNELS",99,[167,297,342,336])],"POPCORN KERNELS"),
    ([("Ceregrow",99,[118,119,367,185]),("Multigrain Cereal",52,[117,208,366,270])],"CEREGROW"),
    ([("BRITANNIA",99,[178,247,267,271]),("marie",99,[155,293,358,354]),
      ("GOLD",90,[166,351,343,401])],"MARIE GOLD"),
])
def test_separate_badges(rows,expected):
    test_adjacent_brand_title(rows,expected)


def test_decode_lifetime(monkeypatch):
    from app.services import ocr_service as service
    calls = []
    monkeypatch.setattr(service.cv2,"imread",lambda f: calls.append(f) or object())
    monkeypatch.setattr(service,"extract_ocr_stage_a",lambda *a,**k:service._read_processed("x"))
    monkeypatch.setattr(service,"extract_ocr_stage_b_refine",lambda r,img,**k:img is service._read_processed("x"))
    assert all(service.extract_ocr_for_image(None,False) for _ in range(2))
    assert calls == ["x","x"]


def test_repeat_contact_crop_after_no_result(monkeypatch):
    from app.services import storage_service, ocr_service
    from app.services.declaration_service import _retry_contact_number
    from app.schemas.inspection import PackageSide
    from tests.test_production_quality_upgrade import _make_img, _make_ocr

    root = Path(__file__).resolve().parents[2]
    photo = root/"frontend/public/sample-batch/sample-04-bisleri/back.jpg"
    monkeypatch.setattr(storage_service, "resolve_stored_path", lambda _:photo)
    calls = []

    def empty_read(*args, **kwargs):
        calls.append(1)
        return "", [], 0, 0

    monkeypatch.setattr(ocr_service, "_run_rapid_paddle_ocr", empty_read)
    side = PackageSide.BACK
    rec = _make_img("care",side)
    row = _make_ocr("care",side,[("Call us at",78,[5,10,405,75])])
    row.lines[0].original_bbox = [5,10,405,75]
    for _ in range(2):
        _retry_contact_number(row,rec)
    assert len(calls)==1
    row.lines[0].original_bbox = [5,12,405,76]
    _retry_contact_number(row,rec)
    assert len(calls)==2


def test_clipped_corporate_initial_requires_cross_side_support():
    from app.services.declaration_service import consolidate_declarations_across_sides
    from app.schemas.inspection import PackageSide as S
    from tests.test_production_quality_upgrade import _make_img, _make_ocr
    company = _make_ocr("back",S.BACK,[("Mfg by: ARLE PRODUCTS PVT.LTD.",94,[10,30,340,62])])
    logo = _make_ocr("front",S.FRONT,[("PARLE",99,[50,70,150,116])])
    mark = _make_ocr("side",S.SIDE,[("PARLE",73,[45,65,135,100])])
    for rows in ([company,logo], [company,logo,mark]):
        records = [_make_img(r.image_id,r.side) for r in rows]
        field = consolidate_declarations_across_sides(rows,records)["manufacturer_name"]
        if len(rows)==2:
            assert field.normalized_value.startswith("ARLE ")
        else:
            assert field.normalized_value.startswith("PARLE ")
            assert field.r1_status.value == "MANUAL_CHECK"
            assert field.primary_image_id=="back"
            assert "ARLE PRODUCTS" in field.extracted_value


def test_marketer_ocr_typo_normalization_recovers_desinutri_entity():
    from app.services.declaration_service import consolidate_declarations_across_sides
    from app.schemas.inspection import PackageSide as S
    from tests.test_production_quality_upgrade import _make_img, _make_ocr
    back = _make_ocr("dn-back", S.BACK, [("Marked y: DESINUTRI FOOS PRIVATE LIVITED", 90.0, [296, 478, 500, 497])])
    field = consolidate_declarations_across_sides([back], [_make_img("dn-back", S.BACK)])["manufacturer_name"]
    assert field.normalized_value == "DESINUTRI FOODS PRIVATE LIMITED"
    assert field.meta.get("role_evidence") == "MARKETER_ONLY"
    assert field.r1_status.value == "MANUAL_CHECK"
