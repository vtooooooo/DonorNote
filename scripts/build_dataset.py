"""Build the synthetic contact-report dataset with hand-written gold labels.

ALL NOTES, NAMES AND CONTACT DETAILS ARE SYNTHETIC. Any resemblance to real people is
coincidental. Emails use example.com and phone numbers use the reserved 555-01xx range.

Notes 1-20 are the DEV split (used while writing the rules).
Notes 21-40 are the TEST split (written alongside dev by the same author).
Notes 41-52 are the HARD split (indirect phrasing, written after the rules were frozen).
Follow-up dates written as "+N" are N days after the meeting date.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

R = []  # (name, meeting_date, officer, note, gold)


def add(name, mdate, officer, note, interests, school, year, sentiment, gift, step, follow, sensitive):
    R.append(dict(constituent_name=name, meeting_date=mdate, officer=officer, note=note.strip(),
                  gold=dict(interests=sorted(interests), school=school, class_year=year, sentiment=sentiment,
                            gift_signal=gift, next_step=step, follow_up=follow, sensitive=sensitive)))


# ---------------- DEV (1-20) ----------------
add("Margaret Chen", "2026-03-02", "J. Alvarez",
    "Met Margaret Chen ('94, Yale College) for coffee in Boston. She lit up talking about financial aid; she was a first-generation student herself and wants to help others like her. She asked us to send a scholarship proposal. Will follow up on March 16, 2026. Her email is mchen94@example.com.",
    ["financial_aid"], "Yale College", 1994, "positive", "ready", "proposal", "2026-03-16", False)
add("David Okafor", "2026-03-04", "J. Alvarez",
    "Phone call with David Okafor, SOM class of 2009. Pleasant conversation about the entrepreneurship program and Tsai CITY. Not ready to talk about giving this year, but open to learning more. Plan to invite him to the founders' showcase event in April.",
    ["entrepreneurship"], "School of Management", 2009, "positive", "exploratory", "event_invite", None, False)
add("Susan Whitfield", "2026-03-05", "K. Brennan",
    "Visited Susan Whitfield at her home. She shared that her husband passed away in January and she is not in a position to think about anything right now. She still loves the Beinecke Library. Will send a condolence card; no ask. Check in again in three months.",
    ["library"], None, None, "neutral", "none", "stewardship_call", "2026-06-05", True)
add("Robert Lindqvist", "2026-03-06", "K. Brennan",
    "Robert Lindqvist (Yale College 1978) called to say he is frustrated with recent campus news and will not be giving this year. He asked that we stop calling him. Please mark do not contact.",
    [], "Yale College", 1978, "negative", "declined", "none", None, True)
add("Priya Raman", "2026-03-09", "J. Alvarez",
    "Lunch with Priya Raman, School of Medicine '05. She is deeply interested in cancer research and asked about endowed fellowships in oncology. She would like to meet the department chair. Scheduling a meeting for 2026-04-02.",
    ["medicine_health", "research"], "School of Medicine", 2005, "positive", "exploratory", "meeting", "2026-04-02", False)
add("Thomas Greene", "2026-03-10", "M. Osei",
    "Quick chat with Tom Greene at the hockey game. Former crew captain, class of 1988. Talked mostly about athletics and the new boathouse. Seemed happy. Will send him a reunion invitation since his 40th is coming up.",
    ["athletics", "reunion_events"], None, 1988, "positive", "none", "event_invite", None, False)
add("Elena Vasquez", "2026-03-11", "M. Osei",
    "Elena Vasquez (School of the Environment, 2012) wants to support climate and clean energy research. She said she's ready to make a pledge and asked for a proposal by end of month. Follow up March 31.",
    ["research", "sustainability"], "School of the Environment", 2012, "positive", "ready", "proposal", "2026-03-31", False)
add("James Whitaker", "2026-03-12", "K. Brennan",
    "Stewardship visit with James Whitaker. Thanked him for last year's scholarship gift; he enjoyed meeting his scholarship student. No new ask. Will call him in two weeks with an update on the student's progress.",
    ["financial_aid"], None, None, "positive", "none", "stewardship_call", "+14", False)
add("Aisha Bello", "2026-03-13", "J. Alvarez",
    "Met Aisha Bello, Law School class of 2015, at the alumni reception in DC. Interested in global programs and the human rights clinic abroad. Maybe open to a conversation about giving next year. Will schedule a follow-up meeting next month.",
    ["global_programs"], "Law School", 2015, "positive", "exploratory", "meeting", None, False)
add("Henry Caldwell", "2026-03-16", "M. Osei",
    "Henry Caldwell said he is not interested in athletics anymore and prefers to focus on the Yale University Art Gallery. He is undecided about a gift. Contact: 203-555-0142. Send him an invitation to the gallery opening on April 10.",
    ["arts"], None, None, "neutral", "exploratory", "event_invite", "2026-04-10", False)
add("Grace Liu", "2026-03-17", "K. Brennan",
    "Grace Liu (YC '01) mentioned her mother is undergoing chemotherapy, so she will be traveling a lot. She remains enthusiastic about medical research at Yale. Hold off on any ask. Check in after the summer.",
    ["medicine_health", "research"], "Yale College", 2001, "positive", "none", "stewardship_call", None, True)
add("Marcus Johnson", "2026-03-18", "J. Alvarez",
    "Marcus Johnson, School of Engineering & Applied Science 2011, runs a startup and wants to mentor student founders. Wants to talk about a gift to the venture fund. Agreed to meet again on 4/8/2026.",
    ["entrepreneurship", "mentoring"], "School of Engineering & Applied Science", 2011, "positive", "exploratory", "meeting", "2026-04-08", False)
add("Olivia Hart", "2026-03-19", "M. Osei",
    "Olivia Hart (School of Music 1999) loves the summer chamber music festival and the arts on campus generally. Not ready to give; just wants to stay connected. Will add her to the concert series mailing and invite her to the spring concert.",
    ["arts"], "School of Music", 1999, "positive", "none", "event_invite", None, False)
add("Benjamin Stroud", "2026-03-20", "K. Brennan",
    "Benjamin Stroud declined to meet. He said he gives to his local hospital instead and does not plan to give to Yale. Polite but firm. No next step.",
    [], None, None, "neutral", "declined", "none", None, False)
add("Fatima Al-Sayed", "2026-03-23", "J. Alvarez",
    "Zoom with Fatima Al-Sayed (School of Public Health, 2017). She wants to fund global health research in East Africa and asked for a written proposal. Very excited. Send proposal within two weeks.",
    ["global_programs", "medicine_health", "research"], "School of Public Health", 2017, "positive", "ready", "proposal", "+14", False)
add("Walter Brooks", "2026-03-24", "M. Osei",
    "Walter Brooks, class of 1965, talked about the library and his love for rare books. He is going through a divorce and asked that we not reach out until fall. Neutral tone.",
    ["library"], None, 1965, "neutral", "none", "none", None, True)
add("Sophie Martin", "2026-03-25", "K. Brennan",
    "Sophie Martin, Divinity School '10, attended the reunion planning committee call. She's enthusiastic about helping with her class reunion and might consider a class gift. Follow-up meeting scheduled for April 14, 2026.",
    ["reunion_events"], "Divinity School", 2010, "positive", "exploratory", "meeting", "2026-04-14", False)
add("Kevin Park", "2026-03-26", "J. Alvarez",
    "Kevin Park, a 2020 Yale College grad, asked about how young alumni can support financial aid. Small gift likely. He is ready to give online and asked for the link. Will send a thank-you call after his gift.",
    ["financial_aid"], "Yale College", 2020, "positive", "ready", "stewardship_call", None, False)
add("Linda Moreau", "2026-03-27", "M. Osei",
    "Linda Moreau seemed disappointed with the way her last gift was acknowledged. Mentioned sustainability work but changed the subject. Need a stewardship call from the dean's office to repair the relationship, ideally next week.",
    ["sustainability"], None, None, "negative", "none", "stewardship_call", "+7", False)
add("Arjun Mehta", "2026-03-30", "K. Brennan",
    "Arjun Mehta (SOM 2003) and I discussed the case for a professorship in sustainable finance and climate. He asked for a formal proposal and indicated a seven-figure range. Follow up on April 20.",
    ["research", "sustainability"], "School of Management", 2003, "positive", "ready", "proposal", "2026-04-20", False)

# ---------------- TEST (21-40) ----------------
add("Catherine Wells", "2026-04-01", "J. Alvarez",
    "Catherine Wells, Yale College class of 1990, attended the Commencement weekend reception. She spoke warmly about the residential college and need-based scholarships. She asked us to put together a proposal for an endowed scholarship. Follow up April 22.",
    ["financial_aid"], "Yale College", 1990, "positive", "ready", "proposal", "2026-04-22", False)
add("Daniel Kim", "2026-04-02", "M. Osei",
    "Daniel Kim (Law School '98) said he is focused on his own foundation for the next couple of years and is not going to give to Yale for now. He might come to the reunion. Neutral conversation.",
    ["reunion_events"], "Law School", 1998, "neutral", "declined", "none", None, False)
add("Rachel Adler", "2026-04-03", "K. Brennan",
    "Coffee with Rachel Adler. She is passionate about the School of Art and wants to support MFA student studios. Open to discussing a gift later in the year. Next step: meet with the dean on May 5, 2026.",
    ["arts"], "School of Art", None, "positive", "exploratory", "meeting", "2026-05-05", False)
add("George Thompson", "2026-04-06", "J. Alvarez",
    "George Thompson, crew '82, called to talk about the rowing program and the boathouse renovation. He wants to make a gift to athletics now and asked for a pledge form. Send a proposal by Friday.",
    ["athletics"], None, 1982, "positive", "ready", "proposal", "+4", False)
add("Nadia Petrova", "2026-04-07", "M. Osei",
    "Nadia Petrova (School of Engineering & Applied Science, 2014) is interested in climate tech startups and the student venture accelerator. Possibly open to giving. Invite her to the climate innovation summit.",
    ["entrepreneurship", "sustainability"], "School of Engineering & Applied Science", 2014, "positive", "exploratory", "event_invite", None, False)
add("Harold Bennett", "2026-04-08", "K. Brennan",
    "Harold Bennett, 1959 grad, recently moved into assisted living after a fall. His daughter answered the phone and asked that we only contact her going forward. He still treasures the Sterling Memorial Library. No ask.",
    ["library"], None, 1959, "neutral", "none", "none", None, True)
add("Isabel Ortiz", "2026-04-09", "J. Alvarez",
    "Isabel Ortiz from the School of Public Health, class of 2008, wants to support community health research in New Haven. She is not ready to commit yet but wants to visit the lab. Schedule a lab visit meeting for April 30.",
    ["medicine_health", "research"], "School of Public Health", 2008, "positive", "exploratory", "meeting", "2026-04-30", False)
add("Michael O'Brien", "2026-04-10", "M. Osei",
    "Michael O'Brien was upset that his son was not admitted. He said he is done with Yale and will not be giving. Do not contact for at least a year.",
    [], None, None, "negative", "declined", "none", None, True)
add("Yuki Tanaka", "2026-04-13", "K. Brennan",
    "Yuki Tanaka (YC 2006) leads an international nonprofit and loves the study abroad fellowships. She committed verbally to a gift and asked for a proposal for global fellowships. Follow up 2026-05-01. Email: ytanaka@example.com.",
    ["global_programs"], "Yale College", 2006, "positive", "ready", "proposal", "2026-05-01", False)
add("Samuel Reed", "2026-04-14", "J. Alvarez",
    "Thank-you visit with Samuel Reed for his gift to the football program. He enjoyed the game day experience. No ask; stewardship only. Call him again in a month.",
    ["athletics"], None, None, "positive", "none", "stewardship_call", "2026-05-14", False)
add("Emily Watson", "2026-04-15", "M. Osei",
    "Emily Watson, Divinity School 1995, shared that she lost her job recently and money is tight. She still wants to stay involved and volunteer for reunion. No ask for now.",
    ["reunion_events"], "Divinity School", 1995, "positive", "none", "none", None, True)
add("Christopher Vance", "2026-04-16", "K. Brennan",
    "Christopher Vance (SOM '12) is a venture capitalist. He wants to fund a prize for student entrepreneurs and asked for a proposal. Follow up in two weeks.",
    ["entrepreneurship"], "School of Management", 2012, "positive", "ready", "proposal", "+14", False)
add("Laura Fischer", "2026-04-17", "J. Alvarez",
    "Laura Fischer, School of the Environment class of 2019, talked about forest conservation research. She hinted she might revisit giving after her move next year. Send her the annual impact report and invite her to the alumni webinar.",
    ["research", "sustainability"], "School of the Environment", 2019, "positive", "exploratory", "event_invite", None, False)
add("Anthony Russo", "2026-04-20", "M. Osei",
    "Anthony Russo was lukewarm. He said Yale already has plenty of money and he is not sure his gift matters. Did not mention any specific interest. Will try a follow-up meeting in the fall.",
    [], None, None, "negative", "exploratory", "meeting", None, False)
add("Hannah Goldberg", "2026-04-21", "K. Brennan",
    "Hannah Goldberg (School of Medicine, 1997) wants to endow a fellowship in pediatric medicine. She asked for a proposal and wants it reviewed by her financial advisor. Follow up on May 12.",
    ["medicine_health", "research"], "School of Medicine", 1997, "positive", "ready", "proposal", "2026-05-12", False)
add("Victor Nguyen", "2026-04-22", "J. Alvarez",
    "Victor Nguyen, Yale College '16, enjoys the a cappella and theater scene. Young alum, not ready to give but happy to attend events. Invite him to the Yale Repertory Theatre alumni night.",
    ["arts"], "Yale College", 2016, "positive", "none", "event_invite", None, False)
add("Patricia Coleman", "2026-04-23", "M. Osei",
    "Patricia Coleman's husband is in hospice care. She called to say she needs to step back from the library council for now. Send flowers; no outreach until she reaches out.",
    ["library"], None, None, "neutral", "none", "none", None, True)
add("Omar Haddad", "2026-04-24", "K. Brennan",
    "Omar Haddad (Law School, 2004) is interested in international human rights programs and global fellowships. Exploring a possible gift. Will meet again on June 3, 2026 in New York.",
    ["global_programs"], "Law School", 2004, "positive", "exploratory", "meeting", "2026-06-03", False)
add("Jennifer Brooks", "2026-04-27", "J. Alvarez",
    "Jennifer Brooks, class of 1985, is chairing her reunion gift committee and wants to support financial aid as the class project. She is ready to lead with her own gift. Set up a planning meeting next week.",
    ["financial_aid", "reunion_events"], None, 1985, "positive", "ready", "meeting", "+7", False)
add("Steven Clarke", "2026-04-28", "M. Osei",
    "Brief call with Steven Clarke. He was busy and did not want to talk. No interests noted. Try again later.",
    [], None, None, "neutral", "none", "none", None, False)

# ---------------- HARD (41-52) ----------------
# Written AFTER the rules were frozen, deliberately using indirect phrasing and few
# lexicon keywords. The rules engine was never changed after seeing these.
add("Theresa Quinn", "2026-05-04", "J. Alvarez",
    "Theresa Quinn rowed all four years and still follows every regatta. She hinted that once her house sale closes she would like to do something meaningful for the team. Pencil in a visit around Memorial Day weekend.",
    ["athletics"], None, None, "positive", "exploratory", "meeting", None, False)
add("Edward Lam", "2026-05-05", "M. Osei",
    "Edward Lam (Pierson '91) said his kids keep him busy and he has not been back to campus in a decade. Pleasant enough but he changed the subject whenever giving came up. Leave him alone for a while.",
    [], "Yale College", 1991, "neutral", "none", "none", None, False)
add("Beatrice Ford", "2026-05-06", "K. Brennan",
    "Beatrice Ford wants students from rural towns like hers to be able to afford New Haven. She told me to draft something she can show her husband and her accountant before the end of June.",
    ["financial_aid"], None, None, "positive", "ready", "proposal", "2026-06-30", False)
add("Ivan Sokolov", "2026-05-07", "J. Alvarez",
    "Ivan Sokolov is a molecular biologist and keeps asking about postdoc support in the Medical School labs. He is weighing a commitment against a gift to his undergraduate alma mater. Bring him to campus to meet the PIs on the 28th.",
    ["medicine_health", "research"], "School of Medicine", None, "positive", "exploratory", "meeting", "2026-05-28", False)
add("Ruth Abernathy", "2026-05-08", "M. Osei",
    "Ruth Abernathy has been caring for her late sister's children since the spring. She appreciated the call but asked for space. She still reads every issue of the alumni magazine.",
    [], None, None, "neutral", "none", "none", None, True)
add("Carlos Mendez", "2026-05-11", "K. Brennan",
    "Carlos Mendez, SOM 2016, sold his company last year. He wants to back the next wave of student-led companies and asked what a named fund would cost. Send figures by the 22nd.",
    ["entrepreneurship"], "School of Management", 2016, "positive", "ready", "proposal", "2026-05-22", False)
add("Dorothy Fields", "2026-05-12", "J. Alvarez",
    "Dorothy Fields spent her career at the Peabody and misses the dinosaur hall. She is in no position to give and said so kindly. Keep her on the museum newsletter.",
    [], None, None, "positive", "declined", "none", None, False)
add("Nathan Price", "2026-05-13", "M. Osei",
    "Nathan Price was curt. He felt the last solicitation was pushy and asked us to route everything through his assistant from now on. Nothing scheduled.",
    [], None, None, "negative", "none", "none", None, True)
add("Mei Chang", "2026-05-14", "K. Brennan",
    "Mei Chang (YSE 2018) restores wetlands for a living and wants Yale foresters to get more field time. She is mulling over a gift for summer field stipends. Touch base again after her fieldwork season ends in August.",
    ["sustainability", "financial_aid"], "School of the Environment", 2018, "positive", "exploratory", "stewardship_call", None, False)
add("Frank Delgado", "2026-05-15", "J. Alvarez",
    "Frank Delgado sings in the alumni Whiffenpoofs reunion group and wants to underwrite their next tour. He said to just tell him the number. Call him Tuesday.",
    ["arts", "reunion_events"], None, None, "positive", "ready", "stewardship_call", "2026-05-19", False)
add("Alice Morgan", "2026-05-18", "M. Osei",
    "Alice Morgan, a retired diplomat, wants undergraduates to spend a semester overseas regardless of their means. She would like to see a budget for a travel grant fund. Reconvene with the Jackson School dean in mid-June.",
    ["global_programs", "financial_aid"], None, None, "positive", "ready", "meeting", None, False)
add("Paul Svensson", "2026-05-19", "K. Brennan",
    "Paul Svensson is recovering from heart surgery and his wife handles his correspondence. He still asks about the hockey team. Send a get-well card only.",
    ["athletics"], None, None, "neutral", "none", "none", None, True)


def main(out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:
        for i, r in enumerate(R, start=1):
            g = r["gold"]
            follow = g.pop("follow_up")
            if follow and follow.startswith("+"):
                follow = (date.fromisoformat(r["meeting_date"]) + timedelta(days=int(follow[1:]))).isoformat()
            g["follow_up_date"] = follow
            row = dict(report_id=f"CR-{i:03d}", split="dev" if i <= 20 else "test" if i <= 40 else "hard",
                       constituent_id=f"CON-{1000 + i}",  # synthetic CRM ids
                       constituent_name=r["constituent_name"], meeting_date=r["meeting_date"],
                       officer=r["officer"], note=r["note"], gold=g)
            f.write(json.dumps(row) + "\n")
    print(f"wrote {len(R)} synthetic reports to {out}")


if __name__ == "__main__":
    main(Path(__file__).resolve().parent.parent / "data" / "synthetic_contact_reports.jsonl")
