from django.test import TestCase, override_settings
from django.urls import reverse

from devices.models import Device, DevicePayload
from dragrace.models import DragRace
from judged.models import JudgedScore
from posts.models import Post
from roundrobin.models import RoundRobinRace
from stopwatch import services as stopwatch
from stopwatch.models import StopwatchRun
from swiss.models import SwissRace
from topspeed import services as topspeed
from . import device_results, leaderboard, stages
from .models import Race
from .testing_factories import make_entry, make_race, make_user


class StageTests(TestCase):
    def setUp(self):
        self.owner = make_user()
        self.race = make_race(self.owner, "Rally")
        self.a = make_entry(self.race, "A")
        self.b = make_entry(self.race, "B")

    def order(self):
        return [(r.position, r.racedriver) for r in stopwatch.sections(self.race)[0].rows]

    def test_total_is_sum_of_best_run_per_stage(self):
        stopwatch.record_time(self.race, self.a, 12.0)
        stopwatch.record_time(self.race, self.a, 10.0)
        stopwatch.record_time(self.race, self.b, 11.0)
        self.assertEqual(stages.start_new_stage(self.race), 2)
        stopwatch.record_time(self.race, self.a, 30.0)
        stopwatch.record_time(self.race, self.b, 20.0)
        rows = stopwatch.sections(self.race)[0].rows
        self.assertEqual([(r.position, r.racedriver, r.best.elapsed_time) for r in rows],
                         [(1, self.b, 31.0), (2, self.a, 40.0)])
        self.assertEqual(rows[1].stage_displays, ["10.00", "30.00"])

    def test_more_stages_completed_ranks_ahead_of_lower_total(self):
        stopwatch.record_time(self.race, self.a, 50.0)
        stopwatch.record_time(self.race, self.b, 10.0)
        stages.start_new_stage(self.race)
        stopwatch.record_time(self.race, self.a, 50.0)
        self.assertEqual(self.order(), [(1, self.a), (2, self.b)])

    def test_stage_without_times_cannot_be_closed(self):
        with self.assertRaises(stages.StageError):
            stages.start_new_stage(self.race)
        stopwatch.record_time(self.race, self.a, 10.0)
        stages.start_new_stage(self.race)
        with self.assertRaises(stages.StageError):   # second press
            stages.start_new_stage(self.race)
        self.race.refresh_from_db()
        self.assertEqual(self.race.current_stage, 2)

    def test_only_rally_and_only_unfinished(self):
        other = make_race(self.owner, "Stopwatch Race")
        stopwatch.record_time(other, make_entry(other, "C"), 10.0)
        with self.assertRaises(stages.StageError):
            stages.start_new_stage(other)
        stopwatch.record_time(self.race, self.a, 10.0)
        stopwatch.finish(self.race)
        with self.assertRaises(stages.StageError):
            stages.start_new_stage(self.race)

    def test_finish_post_uses_totals(self):
        stopwatch.record_time(self.race, self.a, 10.0)
        stopwatch.record_time(self.race, self.b, 5.0)
        stages.start_new_stage(self.race)
        stopwatch.record_time(self.race, self.a, 10.5)
        stopwatch.finish(self.race)
        content = Post.objects.filter(author_object_id=self.race.id).latest('id').content
        self.assertIn("1. 20.50s | A", content)
        self.assertIn("2. 5.00s (1/2 stages) | B", content)

    def test_new_stage_posts_results_of_the_stage_it_closes(self):
        stopwatch.record_time(self.race, self.a, 12.0)
        stopwatch.record_time(self.race, self.a, 10.0)
        stopwatch.record_time(self.race, self.b, 11.0)
        stages.start_new_stage(self.race)
        stopwatch.record_time(self.race, self.b, 20.0)
        stages.start_new_stage(self.race)
        with self.assertRaises(stages.StageError):   # refused: no extra post
            stages.start_new_stage(self.race)

        posts = Post.objects.filter(author_object_id=self.race.id).order_by('id')
        results = [p.content for p in posts if "Results" in p.content]
        self.assertEqual(len(results), 2)
        self.assertIn("Stage 1 Results", results[0])
        self.assertIn("1. 10.00s | A", results[0])
        self.assertIn("2. 11.00s | B", results[0])
        self.assertIn("Stage 2 Results", results[1])
        self.assertIn("1. 20.00s | B", results[1])   # this stage only, not the total
        self.assertNotIn("| A", results[1])
        self.assertIn("Stage 3 started", posts.last().content)   # results come first

    def test_finish_posts_last_stage_before_totals(self):
        stopwatch.record_time(self.race, self.a, 10.0)
        stages.start_new_stage(self.race)
        stopwatch.record_time(self.race, self.a, 20.0)
        stopwatch.finish(self.race)
        posts = Post.objects.filter(author_object_id=self.race.id).order_by('-id')
        self.assertIn("1. 30.00s | A", posts[0].content)
        self.assertIn("Stage 2 Results", posts[1].content)
        self.assertIn("1. 20.00s | A", posts[1].content)

    def test_finish_skips_stage_post_when_it_would_add_nothing(self):
        # Only one stage: the finish post already is that stage's leaderboard.
        stopwatch.record_time(self.race, self.a, 10.0)
        stopwatch.finish(self.race)
        posts = Post.objects.filter(content__contains="Results")
        self.assertFalse(posts.exists())
        # Last stage opened but never run.
        race = make_race(self.owner, "Rally")
        stopwatch.record_time(race, make_entry(race, "C"), 10.0)
        stages.start_new_stage(race)
        stopwatch.finish(race)
        self.assertEqual(posts.all().count(), 1)   # stage 1's only

    def test_new_stage_button_is_owner_only(self):
        stopwatch.record_time(self.race, self.a, 10.0)
        url = reverse("races:new-stage", args=[self.race.uuid])
        self.client.force_login(make_user())
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_login(self.owner)
        response = self.client.post(url, follow=True)
        self.assertContains(response, "Stage 2 started.")
        self.assertContains(self.client.post(url, follow=True), "stage 2 has no times yet")

    @override_settings(DEVICE_RESULTS_ENABLED=True, DEVICE_RESULTS_SINCE="2000-01-01T00:00:00Z")
    def test_universal_new_stage_keeps_payload_order(self):
        device = Device.objects.create(mac="AA:BB:CC:DD:EE:01", name="Handheld", claimed_by=self.owner)
        payloads = [DevicePayload.objects.create(device=device, racedriver_id=rd.id, name=name, value=value)
                    for rd, name, value in [
                        (self.a, "rally", "10.0"), (self.b, "newstage", "1"),
                        (self.b, "newstage", "1"), (self.a, "rally", "20.0")]]
        device_results.process_pending()
        self.assertEqual(list(StopwatchRun.objects.order_by('id').values_list('stage_number', 'elapsed_time')),
                         [(1, 10.0), (2, 20.0)])
        self.race.refresh_from_db()
        self.assertEqual(self.race.current_stage, 2)
        payloads[2].refresh_from_db()
        self.assertTrue(payloads[2].error)


class LeaderboardTests(TestCase):
    def setUp(self):
        self.owner = make_user()
        self.client.force_login(self.owner)

    def page(self, race):
        return self.client.get(reverse("races:leaderboard", args=[race.uuid]))

    def test_every_race_type_renders_and_can_be_ended_empty(self):
        for race_type, _ in Race.RACE_TYPE_CHOICES:
            with self.subTest(race_type):
                race = make_race(self.owner, race_type)
                make_entry(race, "A")
                self.assertContains(self.page(race), "No results yet.")
                self.assertContains(
                    self.client.get(reverse("races:detail", args=[race.uuid])), "Leaderboard", count=1)
                self.client.post(reverse("races:finish", args=[race.uuid]))
                race.refresh_from_db()
                self.assertTrue(race.race_finished and race.entry_locked)
                self.assertNotContains(self.page(race), "End Race")

    def test_rally_shows_stage_columns_and_log(self):
        race = make_race(self.owner, "Rally")
        a = make_entry(race, "Alice")
        stopwatch.record_time(race, a, 10.0)
        stages.start_new_stage(race)
        stopwatch.record_time(race, a, 12.0)
        response = self.page(race)
        self.assertContains(response, "<th>S2</th>")
        self.assertContains(response, "22.00")
        self.assertEqual([line.text for line in response.context["board"].log],
                         ["Stage 2 | Alice (Alice car) | 12.00", "Stage 1 | Alice (Alice car) | 10.00"])

    def test_visibility_matches_detail_page(self):
        race = make_race(self.owner, "Top Speed")
        self.client.logout()
        self.assertEqual(self.page(race).status_code, 302)
        Race.objects.filter(pk=race.pk).update(is_public=True)
        response = self.page(race)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "End Race")

    def test_end_race_is_owner_only_and_posts_results(self):
        race = make_race(self.owner, "Top Speed")
        topspeed.record_topspeed(race, make_entry(race, "A"), 45)
        url = reverse("races:finish", args=[race.uuid])
        self.client.force_login(make_user())
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_login(self.owner)
        self.client.post(url)
        self.client.post(url)   # already finished: no second post
        posts = Post.objects.filter(author_object_id=race.id, content__contains="Winner")
        self.assertEqual(posts.count(), 1)

    def test_head_to_head_types(self):
        for race_type, model in (("Drag Race", DragRace), ("Round Robin", RoundRobinRace),
                                 ("Swiss System", SwissRace)):
            with self.subTest(race_type):
                race = make_race(self.owner, race_type)
                a, b, c = (make_entry(race, n) for n in "ABC")
                model.objects.create(race=race, model1=a, model2=b, winner=b)
                model.objects.create(race=race, model1=b, model2=c)
                board = leaderboard.build(race)
                self.assertEqual([(r.position, r.racedriver, r.best_display) for r in board.sections[0].rows],
                                 [(1, b, "1–0"), (2, a, "0–1"), (None, c, "")])
                self.assertEqual(len(board.log), 1)
                self.assertIn("B (B car) beat A (A car)", board.log[0].text)
                self.assertEqual(self.page(race).status_code, 200)
                self.client.post(reverse("races:finish", args=[race.uuid]))
                race.refresh_from_db()
                self.assertTrue(race.race_finished)

    def test_judged_log_does_not_name_judges(self):
        race = make_race(self.owner, "Judged Event")
        judge = make_user()
        JudgedScore.objects.create(race=race, racedriver=make_entry(race, "A"), judge=judge, score=8.5)
        response = self.page(race)
        self.assertContains(response, "Run 1 | 8.5")
        self.assertNotContains(response, judge.email)
