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
