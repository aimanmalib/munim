"""Every inbound format read from the corpus; SIE answers (Whisper, LightOnOCR, docling, GLiNER2) replayed from fixtures."""

import pytest

from munim import ingest, sie_cache
from munim.extract import classify, extract
from munim.ingest import lang, text
from munim.records import CreditRequest, Dispute, PaymentClaim

INB = "data/inbound/"


def one(name: str):
    recs = extract(ingest.read(INB + name))
    assert len(recs) == 1
    return recs[0]


# text (WhatsApp)
def test_whatsapp_export_gives_body_date_and_sender():
    body, sent_on, sender = text.parse("# header\n[02/12/26, 12:05] Sahu General Store: bill 1443 ka 30020\nsecond line\n")
    assert (body, sent_on, sender) == ("bill 1443 ka 30020\nsecond line", "2026-12-02", "Sahu General Store")


def test_text_payment_is_typed():
    r = one("in-001-text-hinglish.txt")
    assert isinstance(r, PaymentClaim) and r.amount == 30020.0 and isinstance(r.amount, float)
    assert r.invoice_refs == ["INV-1443"] and r.date == "2026-12-02" and r.language == "hinglish"


def test_text_credit_request_and_dispute():
    ext = one("in-015-text-hinglish.txt")
    assert isinstance(ext, CreditRequest) and ext.days == 15 and ext.invoice_refs == ["INV-1395"] and not ext.is_order
    order = one("in-020-text-en.txt")
    assert isinstance(order, CreditRequest) and order.is_order and order.amount == 59100
    dis = one("in-021-text-mr.txt")
    assert isinstance(dis, Dispute) and dis.amount == 2300 and dis.language == "mr"


def test_text_flags_partial_and_early_discount():
    assert one("in-009-text-hinglish.txt").says_partial
    assert one("in-011-text-en.txt").early_discount_claimed
    assert one("in-010-text-hinglish.txt").says_rounded


@pytest.mark.parametrize("sample,code", [("बिल क्र. INV-1428 चे Rs. 45450 रुपये आज फोनपे वर पाठवले आहेत.", "mr"),
                                         ("बिल 1357 का ₹44,490 रुपये का पेमेंट आज UPI से कर दिया है।", "hi"),
                                         ("Bill 1391 ke 3178 bhej diye, chillar adjust kar lena", "hinglish"),
                                         ("Transferred 22,850 against invoice 1441 today via UPI. Please confirm.", "en")])
def test_language_detection(sample, code):
    assert lang.detect(sample) == code


# voice (SIE Whisper)
def test_voice_hindi_transcript_to_claim():
    r = one("in-023-voice-hi.mp3")
    assert r.source_format == "voice" and r.language == "hi"
    assert r.amount == 6930 and r.invoice_refs == ["INV-1437"] and r.payer_hints[0] == "श्री कृष्ण स्टोर"


def test_voice_marathi_spoken_amount():
    r = one("in-026-voice-mr.mp3")
    assert r.language == "mr" and r.amount == 5000 and r.says_partial


# image (SIE LightOnOCR)
def test_slip_read_back_from_gurmukhi():
    doc = ingest.read(INB + "in-032-image-mr.jpg")
    assert "रककम" in doc.text and not any(0x0A00 <= ord(c) <= 0x0A7F for c in doc.text)
    r = extract(doc)[0]
    assert r.amount == 4010 and r.invoice_refs == ["INV-1239"] and r.date == "2026-12-02"


def test_slip_latex_wrappers_and_label_removed():
    doc = ingest.read(INB + "in-031-image-hi.jpg")
    assert "$" not in doc.text and "SYNTHETIC" not in doc.text and doc.synthetic
    r = extract(doc)[0]
    assert r.amount == 2580 and r.invoice_refs == ["INV-1434"] and "वैन मेडिकल अँड ननरल" in r.payer_hints


def test_slip_without_bill_number_has_no_ref():
    r = one("in-038-image-hi.jpg")
    assert r.amount == 10000 and r.invoice_refs == []


# UPI CSV
def test_upi_csv_rows_are_typed():
    recs = extract(ingest.read(INB + "in-039-upi_csv-en.csv"))
    assert [r.amount for r in recs] == [48940.0, 19310.0, 7840.0]
    assert recs[0].invoice_refs == ["INV-1430"] and recs[0].vpa == "joshidepartmen@paytm" and recs[0].method == "UPI"
    assert recs[1].invoice_refs == [] and recs[2].date == "2026-12-01"


def test_upi_csv_drops_failed_transactions(tmp_path):
    f = tmp_path / "x.csv"
    f.write_text("Date,Payer Name,Payer VPA,Amount (INR),Status,Remarks\n2026-12-01,A,a@ybl,100.00,FAILED,\n"
                 "2026-12-01,B,b@ybl,250.00,SUCCESS,bill 1201\n")
    recs = extract(ingest.read(f))
    assert [(r.payer, r.amount, r.invoice_refs) for r in recs] == [("B", 250.0, ["INV-1201"])]


# PDF statement (SIE docling)
def test_pdf_statement_keeps_only_credits():
    doc = ingest.read(INB + "in-045-pdf-en.pdf")
    assert [r["amount"] for r in doc.rows] == [54470.0, 5790.0, 7330.0]
    assert "ELECTRICITY" not in " ".join(r["narration"] for r in doc.rows)


def test_pdf_neft_and_upi_narrations_split():
    recs = extract(ingest.read(INB + "in-046-pdf-en.pdf"))
    assert recs[0].payer == "MAHENDRA RATHORE" and recs[0].invoice_refs == ["INV-1388"] and recs[0].method == "NEFT"
    assert recs[1].utr == "814793232023" and recs[1].invoice_refs == ["INV-1406"] and recs[1].date == "2026-12-01"


# classification + record/replay
def test_classify_order_of_precedence():
    assert classify("5 carton kam aaye, credit note bana do") == "dispute"
    assert classify("Kal tak 89000 ka maal bhej do udhaar pe") == "credit_request"
    assert classify("30020 GPay kar diya") == "payment"


def test_offline_missing_fixture_is_an_error(monkeypatch):
    monkeypatch.setenv("MUNIM_OFFLINE", "1")
    doc = ingest.Document(source="x", format="text", text="never recorded sentence 98765", language="en")
    with pytest.raises(sie_cache.MissingFixture):
        extract(doc)
    assert extract(doc, use_sie=False)[0].amount == 98765


def test_recorded_sie_failure_degrades_to_rules():
    r = one("in-025-voice-hi.mp3")  # GLiNER2 answered with a server error for this transcript (recorded)
    assert r.amount == 8000 and r.invoice_refs == ["INV-1444"]


def test_generated_voice_note_is_marked_synthetic(tmp_path):
    # MP3s carry no text label: the generator's voice manifest is what marks them synthetic (regression: was False).
    from munim import ingest

    assert ingest.read("data/inbound/in-026-voice-mr.mp3").synthetic is True
    assert ingest._generated_voice(tmp_path / "in-026-voice-mr.mp3") is False  # same name outside data/inbound
