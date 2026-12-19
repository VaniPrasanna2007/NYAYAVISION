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
            if role==UserRole.VIEWER:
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
