from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from builds.models import Build
from clubs.models import Club
from drivers.models import Driver
from teams.models import Team
from tracks.models import Track

User = get_user_model()


class CrudDeleteViewTests(TestCase):
    """
    DeleteView submits a plain Form with no `.instance`, which used to crash
    CrudContextMixin.form_valid() with a 500 on every delete.
    """

    cases = [
        ("builds", Build),
        ("clubs", Club),
        ("drivers", Driver),
        ("teams", Team),
        ("tracks", Track),
    ]

    def setUp(self):
        self.owner = User.objects.create_user(email="owner@test.com", password="testpass")
        self.other = User.objects.create_user(email="other@test.com", password="testpass")

    def test_owner_can_delete(self):
        self.client.force_login(self.owner)
        for namespace, model in self.cases:
            with self.subTest(namespace):
                obj = model.objects.create(display_name="Delete Me", owner=self.owner)
                url = reverse(f"{namespace}:delete", kwargs={"uuid": obj.uuid})
                self.assertEqual(self.client.get(url).status_code, 200)
                response = self.client.post(url)
                self.assertRedirects(
                    response, f"/{namespace}/", fetch_redirect_response=False)
                self.assertFalse(model.objects.filter(pk=obj.pk).exists())

    def test_non_owner_cannot_delete(self):
        self.client.force_login(self.other)
        for namespace, model in self.cases:
            with self.subTest(namespace):
                obj = model.objects.create(display_name="Keep Me", owner=self.owner)
                url = reverse(f"{namespace}:delete", kwargs={"uuid": obj.uuid})
                self.assertEqual(self.client.post(url).status_code, 404)
                self.assertTrue(model.objects.filter(pk=obj.pk).exists())
