# Capstone Proposal: Saguaro Front Desk

Problem: Saguaro Family Health & Massage, a small family practice and massage clinic, gets about 60 calls a day, and most are the same questions about hours, Friday massage, insurance, video visits and open times; at about four minutes each, that is four hours of the only receptionist's day spent away from the patients at the desk, and people who call after hours give up or call again the next day.

Who uses it: Patients and massage clients send requests in writing at any time, and the front-desk receptionist reviews the drafted replies several times a day, every day the office is open.

Techniques: Prompt engineering, because the rules about safety, medical advice, refills and tone must be followed the same way every time; RAG, because every answer must come from the practice's own handbook and not from general knowledge; and an agent with tools, because booking needs several steps in order (pick the service, search open times, check the service's rules, hold a slot, save a draft).

Human oversight: Approval required, because the tool can only hold a time and draft a reply, and a receptionist must approve every booking and send every reply, since a wrong time or a wrong answer about a medical practice would reach a real patient.

Saguaro Family Health & Massage is a made-up practice: every name, price, policy and patient in this project is invented. The test cases are in [week-06/test-cases.csv](../week-06/test-cases.csv).
