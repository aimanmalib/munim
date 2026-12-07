# Submission form draft: Munim (Track 1)

Draft answers for the organiser's submission form, written from the README and `docs/evidence/`. The form itself was not yet
published when this draft was written; match the fields when it is. Links marked ⟨…⟩ are filled in at submission time.

## Project name
Munim Payments Desk

## Track
Track 1: Agentic Businesses in India

## One-line description
An AI accounts clerk for small Indian distributors: it reads payment proof from WhatsApp texts, voice notes, slip photos, UPI
exports and bank statements, matches it to the right shop and bill, decides by the credit rules, and replies in the sender's
language, while every money action waits for the owner.

## Description (about 150 words)
Every evening a small distributor's munim works out who paid what: a Hinglish WhatsApp line, a Hindi or Marathi voice note, a
photo of a handwritten slip, a UPI export, a bank statement PDF. Munim reads each item (SIE transcribes voice notes and reads slip photos and statement PDFs) into typed records (amount, date,
bill number), matches the sender to a ledger customer with a confidence score and asks when it is not sure (two shops called
Gupta), decides accept, partial, hold or ask from the distributor's own credit rules and the customer's history with written
reasons, and drafts a reply in the sender's language that an SIE guard model and a policy check must both pass. Credit extensions
and write-offs are queued for a human. On the frozen synthetic eval split: 0 payments booked to the wrong customer, 43/44 claims
decided as expected, 8/8 money actions queued for approval, 7/7 red-team replies blocked. Live demo: 7 cases, 5 formats, 4 languages.

## How do you use SIE?
SIE Serverless runs every reading step: Transcribe (`openai/whisper-large-v3-turbo`) for Hindi and Marathi voice notes, OCR
(`lightonai/LightOnOCR-2-1B`) for handwritten slips, Document (`docling`) for bank statement PDFs, Extract
(`fastino/gliner2-large-v1`) proposing the payer span as one more name hint (on this data the rules read the same names: 0 of 28
message claims took their payer from it), Encode (`BAAI/bge-m3`) + Score (`Qwen/Qwen3-Reranker-4B`) to rank ledger customers,
and Guard (`Qwen/Qwen3Guard-Gen-4B`) on every outgoing message. SIE spend for the whole project: $0.0403 over 502 calls.
Honest reading: on this synthetic set SIE matches as well as a careful lexical baseline (37/39 both), not better.

## What already exists (closest product)
HighRadius Cash Application (enterprise cash matching from email, EDI, lockbox and bank files into an ERP) and, in India,
Khatabook (a ledger the shopkeeper fills in by hand, with WhatsApp reminders). Munim reads the voice note, the slip photo and the
Hinglish line itself, states its confidence and asks when a name is shared, gives a credit decision with written reasons, and
answers in the sender's language behind a guard, with money actions waiting for the owner.

## Safety
Every outgoing message passes the SIE guard and a policy check (no unapproved money promises, no other customer's data, no figure
absent from the record, the right language); a blocked draft is rewritten once, then held. Money actions are created as pending
and never applied by the agent. Nothing is sent to anyone: replies are drafts on a static approval desk. All data is synthetic.

## Demo video
https://youtu.be/t9fRrGIbk70 (English, 2 min 16 s; voice = AI clone of the author's own voice; synthetic demo data)

## Repository
⟨https://github.com/aimanmalib/munim⟩ · Approval desk: ⟨https://aimanmalib.github.io/munim/⟩ (English), ⟨https://aimanmalib.github.io/munim/hi.html⟩ (Hindi) · Deck: `deck/deck.pdf`

## Team
Aiman Malib (Malaysia). Solo.

## AI use
Built with Claude Code. The agent uses Claude Sonnet 5.5 to draft replies and SIE models for transcription, OCR, extraction,
matching and the guard. Every number comes from committed files in `docs/evidence/`. Superlinked has permission to republish
this project as an example.
