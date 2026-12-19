from copy import deepcopy
import hashlib

import cv2
import numpy as np
import pytest

from eval.validate_intake import template, validate, score, evaluate
from eval.evaluate_r2_rules import _build_scan_doc
from tests.test_r2_safety import CASES, evaluate as rules


def control(tmp_path,kind):
    # Optical validation control only. Never inserted in either benchmark.
    raw = cv2.imencode(".png",np.zeros((280,300),np.uint8))[1].tobytes()
    (tmp_path/"control.png").write_bytes(raw)
    data = template(kind)
    case = data["cases"][0]
    case.update(case_id="control",product_id="control",product_context=dict(product_name="Test",category="chips_snacks"),
                review=dict(annotator_id="a",reviewer_id="b",reviewed_on="2025-01-01",signed_record_ref="test"))
    im = case["images"][0]
    im.update(filename="control.png",side="front",image_id="front",source="validation control",
              sha256=hashlib.sha256(raw).hexdigest(),permission_ref="test",original_verified=True,
              visual_duplicate_check=True,scripts=["English"])
    if kind=="R1":
        for field in im["fields"].values():
            field.update(status="UNREADABLE",reason="test")
    else:
        case["targets"][0].update(rule_id="LM-PCR-R6-1E",issue_code="MRP_TAX_WORDING",positive=True,
            evidence_text="unit test",image_id="front",region=[0,0,290,220],applicability="test")
    return data


def test_intake_duplicates_and_independence(tmp_path):
    data = control(tmp_path,"R1")
    case = data["cases"][0]
    assert validate(data,tmp_path)["originals"] == 1
    case["images"].append(dict(deepcopy(case["images"][0]),image_id="second"))
    with pytest.raises(ValueError,match="SHA-256"):
        validate(data,tmp_path)
    case["images"].pop()
    case["review"]["reviewer_id"]=" A "
    with pytest.raises(ValueError,match="Independent"):
        validate(data,tmp_path)


def test_script_requires_transcription(tmp_path):
    data = control(tmp_path,"R1")
    im=data["cases"][0]["images"][0]
    im["fields"]["mrp"].update(status="VISIBLE",language="Telugu",text="20")
    with pytest.raises(ValueError,match="original script"):
        validate(data,tmp_path)


def test_issue_intake_no_credit_for_retake(tmp_path):
    data=control(tmp_path,"R2")
    assert validate(data,tmp_path)["cases"]==1
    result=evaluate(data,tmp_path)
    assert result["metrics"]["fn"]==1 and result["shortfall"]==19
    assert result["acceptance"]=="BLOCKED"


def test_issue_requires_same_rule_issue_and_region():
    doc=_build_scan_doc(CASES[2])
    finding=rules(doc)
    target=dict(rule_id=finding["rule_id"],issue_code="MRP_TAX_WORDING",
                positive=True,region=[0,0,220,50],image_id=doc["images"][0]["image_id"])
    assert score(target,finding,doc)["outcome"]=="TP"
    for key,value in (("rule_id","OTHER"),("issue_code","OTHER"),("region",[0,130,100,200]),("image_id","other")):
        assert score(dict(target,**{key:value}),finding,doc)["outcome"]=="FN"
    negative=dict(target,positive=False,issue_code="")
    assert score(negative,finding,doc)["outcome"]=="FP"
    assert score(negative,None,doc)["outcome"]=="TN"
