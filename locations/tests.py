from django.test import TestCase
from django.core.exceptions import ValidationError
from django.urls import reverse
from tracks.models import Track
from .models import Location, LocationTrack
from .forms import LocationForm
from django.contrib.auth import get_user_model

User = get_user_model()

class LocationModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="tester@test.com", password="pass")

    def test_create_location_valid(self):
        loc = Location.objects.create(
            display_name="Test Track",
            latitude=45.123456,
            longitude=-73.654321,
            owner=self.user,
            is_active=True
        )
        self.assertEqual(str(loc), "Test Track")
        self.assertTrue(loc.is_active)

    def test_invalid_latitude_raises(self):
        loc = Location(
            display_name="Invalid Latitude",
            latitude=100,  # invalid
            longitude=0,
            owner=self.user
        )
        with self.assertRaises(ValidationError) as cm:
            loc.full_clean()
        self.assertIn("latitude", cm.exception.message_dict)

    def test_invalid_longitude_raises(self):
        loc = Location(
            display_name="Invalid Longitude",
            latitude=0,
            longitude=200,  # invalid
            owner=self.user
        )
        with self.assertRaises(ValidationError) as cm:
            loc.full_clean()
        self.assertIn("longitude", cm.exception.message_dict)

class LocationFormTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="tester@test.com", password="pass")

    def test_form_valid_data(self):
        form_data = {
            "display_name": "Form Track",
            "latitude": 40.123456,
            "longitude": -70.654321,
            "is_active": True
        }
        form = LocationForm(data=form_data)
        self.assertTrue(form.is_valid())
        loc = form.save(commit=False)
        loc.owner = self.user
        loc.save()
        self.assertEqual(Location.objects.count(), 1)
        self.assertEqual(str(loc), "Form Track")

    def test_form_invalid_latitude(self):
        form_data = {
            "display_name": "Bad Track",
            "latitude": 91,  # invalid
            "longitude": 0,
            "is_active": True
        }
        form = LocationForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn("latitude", form.errors)


class LocationTrackViewTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="owner@test.com", password="pass")
        self.other = User.objects.create_user(email="other@test.com", password="pass")
        self.location = self._location("Home")
        self.track = Track.objects.create(display_name="Oval", owner=self.owner)

    def _location(self, name):
        return Location.objects.create(
            display_name=name, latitude=0, longitude=0, owner=self.owner)

    def _link(self):
        return LocationTrack.objects.create(location=self.location, track=self.track)

    def _add_url(self):
        return reverse("locations:track-add", kwargs={"uuid": self.location.uuid})

    def _remove_url(self, link, location=None):
        location = location or self.location
        return reverse(
            "locations:track-remove", kwargs={"uuid": location.uuid, "pk": link.pk})

    def _advanced_url(self):
        return reverse("locations:advanced", kwargs={"uuid": self.location.uuid})

    def test_owner_can_add_track(self):
        self.client.force_login(self.owner)
        response = self.client.post(self._add_url(), {"track": self.track.pk})
        self.assertRedirects(response, self._advanced_url())
        self.assertTrue(self.location.location_tracks.filter(track=self.track).exists())

    def test_non_owner_cannot_add_track(self):
        self.client.force_login(self.other)
        response = self.client.post(self._add_url(), {"track": self.track.pk})
        self.assertEqual(response.status_code, 404)
        self.assertFalse(LocationTrack.objects.exists())

    def test_owner_can_remove_track(self):
        link = self._link()
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self._remove_url(link)).status_code, 200)
        response = self.client.post(self._remove_url(link))
        self.assertRedirects(response, self._advanced_url())
        self.assertFalse(LocationTrack.objects.exists())
        self.assertTrue(Track.objects.filter(pk=self.track.pk).exists())

    def test_non_owner_cannot_remove_track(self):
        link = self._link()
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self._remove_url(link)).status_code, 404)
        self.assertTrue(LocationTrack.objects.filter(pk=link.pk).exists())

    def test_cannot_remove_track_through_another_location(self):
        link = self._link()
        elsewhere = self._location("Elsewhere")
        self.client.force_login(self.owner)
        response = self.client.post(self._remove_url(link, elsewhere))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(LocationTrack.objects.filter(pk=link.pk).exists())
