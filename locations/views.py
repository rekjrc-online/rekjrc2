from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from crud.views import CrudContextMixin, CrudAuthMixin, PublicDetailMixin
from .models import Location, LocationTrack
from .forms import LocationForm

class List_(CrudAuthMixin, CrudContextMixin, ListView):
    model = Location
    template_name = "crud/list.html"

class Detail_(PublicDetailMixin, CrudContextMixin, DetailView):
    model = Location
    template_name = "crud/detail.html"
    slug_field = "uuid"
    slug_url_kwarg = "uuid"

class Create_(CrudAuthMixin, CrudContextMixin, CreateView):
    model = Location
    form_class = LocationForm
    action = "Create"
    template_name = "crud/form.html"

class Update_(CrudAuthMixin, CrudContextMixin, UpdateView):
    model = Location
    form_class = LocationForm
    action = "Edit"
    template_name = "crud/form.html"
    slug_field = "uuid"
    slug_url_kwarg = "uuid"

class Delete_(CrudAuthMixin, CrudContextMixin, DeleteView):
    model = Location
    template_name = "crud/confirm_delete.html"
    success_url = "/locations/"
    slug_field = "uuid"
    slug_url_kwarg = "uuid"

class Advanced_(CrudAuthMixin, CrudContextMixin, DetailView):
    model = Location
    template_name = "locations/advanced.html"
    slug_field = "uuid"
    slug_url_kwarg = "uuid"

class LocationTrackAdd_(CrudAuthMixin, CrudContextMixin, CreateView):
    model = LocationTrack
    fields = ["track"]
    template_name = "crud/form.html"
    action = "Add"
    model_name = "Location Track"

    def form_valid(self, form):
        # Owner-only, same as the event Add/Remove views: the button is hidden
        # from non-owners, but the URL itself has to enforce it.
        location = get_object_or_404(
            Location, uuid=self.kwargs["uuid"], owner=self.request.user)
        form.instance.location = location
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("locations:advanced", kwargs={"uuid": self.kwargs["uuid"]})

class LocationTrackRemove_(CrudAuthMixin, CrudContextMixin, DeleteView):
    model = LocationTrack
    template_name = "crud/confirm_delete.html"
    model_name = "Location Track"

    def get_object(self, queryset=None):
        # The uuid in the URL is the Location's; pk is the LocationTrack's.
        location = get_object_or_404(
            Location, uuid=self.kwargs["uuid"], owner=self.request.user)
        return get_object_or_404(
            LocationTrack, pk=self.kwargs["pk"], location=location)

    def get_success_url(self):
        return reverse("locations:advanced", kwargs={"uuid": self.kwargs["uuid"]})
