# libros/views.py
from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,  # nuevo
    UserPassesTestMixin,
)
from django.db.models import Avg
from django.shortcuts import get_object_or_404
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)  # cambia
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin  # nuevo
from django.contrib.messages.views import SuccessMessageMixin  # nuevo
from ordenes.models import Orden

from django.urls import reverse_lazy


from .forms import FormularioResena
from .models import Libro, Resena


class VistaListaLibros(ListView):
    model = Libro
    context_object_name = "libros"
    template_name = "libros/lista_libros.html"

    def get_queryset(self):
        return super().get_queryset().annotate(promedio=Avg("resenas__calificacion"))


class VistaDetalleLibro(DetailView):
    model = Libro
    context_object_name = "libro"
    template_name = "libros/detalle_libro.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["ya_reseno"] = (
            self.request.user.is_authenticated
            and self.object.resenas.filter(autor=self.request.user).exists()
        )
        context["ya_comprado"] = (
            self.request.user.is_authenticated
            and Orden.objects.filter(
                comprador=self.request.user,
                libro=self.object,
                estado=Orden.Estado.PAGADA,
            ).exists()
        )
        context["form"] = FormularioResena()
        return context


class VistaNuevaResena(LoginRequiredMixin, CreateView):
    model = Resena
    form_class = FormularioResena
    template_name = "libros/detalle_libro.html"
    http_method_names = ["post"]

    def setup(self, request, *args, **kwargs):
        super().setup(request, *args, **kwargs)
        self.libro = get_object_or_404(Libro, pk=kwargs["pk"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["libro"] = self.libro
        return context

    def form_valid(self, form):
        if self.libro.resenas.filter(autor=self.request.user).exists():
            form.add_error(None, "Ya escribiste una reseña de este libro.")
            return self.form_invalid(form)
        form.instance.libro = self.libro
        form.instance.autor = self.request.user
        return super().form_valid(form)


class VistaEditarResena(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Resena
    form_class = FormularioResena
    template_name = "libros/detalle_libro.html"
    pk_url_kwarg = "resena_pk"

    def get_queryset(self):
        return super().get_queryset().filter(libro_id=self.kwargs["pk"])

    def test_func(self):
        return self.get_object().autor_id == self.request.user.pk

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["libro"] = self.object.libro
        context["ya_reseno"] = True
        context["editando"] = True
        return context


class VistaNuevoLibro(PermissionRequiredMixin, CreateView):  # cambia
    model = Libro
    fields = ["titulo", "autor", "precio", "portada", "muestra"]
    template_name = "libros/nuevo_libro.html"
    permission_required = "libros.add_libro"  # nuevo

    def test_func(self):
        return self.request.user.is_staff


class VistaEditarLibro(PermissionRequiredMixin, UpdateView):
    model = Libro
    fields = ["titulo", "autor", "precio", "portada", "muestra"]
    template_name = "libros/nuevo_libro.html"
    permission_required = "libros.change_libro"

class VistaEliminarResena(  # nuevo
    LoginRequiredMixin, UserPassesTestMixin, SuccessMessageMixin, DeleteView
):
    model = Resena
    template_name = "libros/eliminar_resena.html"
    success_message = "Se eliminó la reseña."

    def test_func(self):
        usuario = self.request.user
        return self.get_object().autor == usuario or usuario.has_perm(
            "libros.moderar_resenas"
        )

    def get_success_url(self):
        return self.object.libro.get_absolute_url()


class VistaEliminarLibro(PermissionRequiredMixin, DeleteView):
    model = Libro
    template_name = "libros/eliminar_libro.html"
    permission_required = "libros.delete_libro"
    success_url = reverse_lazy("lista_libros")