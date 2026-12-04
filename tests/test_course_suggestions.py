import os
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.pilot_db import open_database
from course_test_role import grant_test_moderator
from pilot_acceptance import checked, profile


@unittest.skipUnless(os.getenv("REMI_RUN_DB_TESTS") == "1" and os.getenv("PGDATABASE", "").endswith("_demo"),
                     "Требуется синтетическая база")
class CourseSuggestions(unittest.TestCase):
    def test_role_visibility_and_decision_lifecycle(self):
        student, _ = profile("Ученик")
        teacher, auth = profile("Преподаватель")
        grant_test_moderator(auth["email"])
        guest = TestClient(app)
        root = "/api/course-suggestions"
        private = "/moderator/courses"
        preview = checked(student.get("/api/learn/control/preview"))
        skill, other = [n["competency_id"] for n in preview["nodes"][:2]]
        materials = f"/api/learn/control/skills/{skill}"
        title = "Курс " + uuid4().hex
        body = {"competency_id":skill, "title":title, "url":"https://example.invalid/course"}
        self.assertEqual(guest.post(root,json=body).status_code,401)
        self.assertEqual(student.post(root,json=dict(body,status="approved")).status_code,422)
        self.assertEqual(student.post(root,json=dict(body,url="javascript:void(0)")).status_code,422)
        self.assertEqual(student.post(root,json=dict(body,title="  ")).status_code,422)
        self.assertEqual(student.post(root,json=dict(body,competency_id=2147483647)).status_code,404)
        item = checked(student.post(root,json=body))
        rejected_title = title + " — второй"
        other_item = checked(student.post(root,json=dict(body,title=rejected_title)))
        self.assertEqual(item["status"],"pending")
        decision = f"{root}/{item['course_id']}/decision"
        for client,code in [(guest,401),(student,403)]:
            self.assertEqual(client.get(private).status_code,code)
            self.assertEqual(client.get(root+"/pending").status_code,code)
            self.assertEqual(client.post(decision,json={"status":"approved"}).status_code,code)
        self.assertEqual(teacher.get(private).status_code,200)
        self.assertEqual(guest.get("/static/course_moderation.html").status_code,404)
        self.assertFalse(checked(student.get("/api/account/me"))["moderator"])
        self.assertTrue(checked(teacher.get("/api/account/me"))["moderator"])
        def titles(client,path):
            return {r["title"] for r in checked(client.get(path))["items"]}
        self.assertNotIn(title,titles(guest,materials+"/courses"))
        self.assertNotIn(title,titles(student,materials+"/materials"))
        queue = checked(teacher.get(root+"/pending"))
        self.assertIn(item["course_id"],[r["course_id"] for r in queue])
        checked(teacher.post(decision,json={"status":"approved"}))
        checked(teacher.post(f"{root}/{other_item['course_id']}/decision",json={"status":"rejected"}))
        self.assertEqual(teacher.post(decision,json={"status":"rejected"}).status_code,409)
        for client,suffix in [(guest,"/courses"),(student,"/materials")]:
            visible = titles(client,materials+suffix)
            self.assertIn(title,visible)
            self.assertNotIn(rejected_title,visible)
        self.assertNotIn(title,titles(guest,f"/api/learn/control/skills/{other}/courses"))
        queue = checked(teacher.get(root+"/pending"))
        self.assertFalse({item["course_id"],other_item["course_id"]} & {r["course_id"] for r in queue})
        with open_database() as db:
            stats = db.execute("SELECT vote_count,rating_sum FROM course_suggestions WHERE course_id=%s",
                               (item["course_id"],)).fetchone()
            self.assertEqual(stats,{"vote_count":0,"rating_sum":0})
