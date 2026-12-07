# Saguaro Front Desk: An AI Assistant for a Medical and Massage Practice

## What It Does

A small family practice with a massage clinic gets about 60 calls a day on its four medical days (Monday to Thursday), and most of them are the same questions: Are you open Friday? Do you take insurance for massage? Can I do a video visit? Can I come in tomorrow? Each one pulls the receptionist away from patients at the desk. Saguaro Front Desk lets patients and massage customers send their question or appointment request in writing, any time. The tool answers from the practice's own handbook, finds an open time that fits the service's rules (Friday is massage only, telehealth is for established patients, prenatal massage starts at 13 weeks), places a tentative hold, and drafts a reply. The receptionist reads the draft, approves or releases the held time, and sends the reply, so a person checks everything before it reaches a patient. Saguaro Family Health & Massage is a made-up practice: every name, price, policy and patient in this project is invented.

## Demo

Demo video: [watch the narrated demo](video/demo.mp4) (4 min 11 s, a narrated screen recording of the tool at work). It is a 291 MB file stored with Git LFS; if it does not play on GitHub, use the download button on that page.

Screenshots of the web page:

**Patient tab:** a patient or massage client writes a question or appointment request. The emergency notice is always at the top.

![The Patient tab: the request form with the 911 and 988 emergency notice](images/patient-tab.png)

**Front desk tab:** the receptionist sees every request waiting for review, with the patient's message, any held time and the drafted reply, which can be edited before it is sent.

![The Front desk tab: 11 requests waiting for review, showing a patient's question about Friday hours and the drafted reply](images/front-desk-tab.png)

## How to Run

From the repository folder, with Python 3.13:

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r Capstone\requirements.txt
```

Put your Anthropic API key in `API-Key.txt` in the folder above the repository (or set the `ANTHROPIC_API_KEY` environment variable). The key is read at runtime and never saved in the project.

Web page (Patient and Front desk tabs):

```
.venv\Scripts\streamlit.exe run Capstone\app.py
```

Command line (one request):

```
.venv\Scripts\python.exe Capstone\frontdesk.py --name "Jo Rivera" --contact 480-555-0101 --patient established "Can I get a massage Friday afternoon?"
```

Every request is logged to `Capstone/runs/log.jsonl`.

## Next Steps

- **Follow-up text survey.** After a visit or massage, send the patient a short text survey (for example: "How was your visit? Reply 1 to 5" and "Anything we could do better?"), and collect the answers for the practice manager. Kept out of this version so the tool does one job well; a first step would be showing a ready-to-send survey text when the receptionist approves a booking.
