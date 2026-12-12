# libros/views.py
from decimal import Decimal, InvalidOperation

from django.contrib.auth.mixins import (
    LoginRequiredMixin,
    PermissionRequiredMixin,  # nuevo
    UserPassesTestMixin,
)
from django.contrib.postgres.search import SearchQuery, SearchVector
from django.db.models import Avg, Count, OuterRef, Subquery
from django.shortcuts import get_object_or_404
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)  # cambia
from django.contrib.messages.views import SuccessMessageMixin  # nuevo
from django.core.cache import cache
from django.core.cache.utils import make_template_fragment_key
from django.core.paginator import Paginator
from ordenes.models import Orden

from django.urls import reverse_lazy


from .forms import FormularioResena
from .models import Libro, Resena


class VistaListaLibros(ListView):
    model = Libro
    context_object_name = "libros"
    template_name = "libros/lista_libros.html"
    paginate_by = 5

    def get_queryset(self):
        return (
            super()
            .get_queryset()
            .order_by("titulo", "pk")
            .annotate(promedio=Avg("resenas__calificacion"))
        )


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
        context.update(datos_de_resenas(self.object))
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
        context.update(datos_de_resenas(self.libro))
        return context

    def form_valid(self, form):
        if self.libro.resenas.filter(autor=self.request.user).exists():
            form.add_error(None, "Ya escribiste una reseña de este libro.")
            return self.form_invalid(form)
        form.instance.libro = self.libro
        form.instance.autor = self.request.user
        response = super().form_valid(form)
        invalidar_cache_lista_libros()
        return response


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
        context.update(datos_de_resenas(self.object.libro))
        return context


class VistaNuevoLibro(PermissionRequiredMixin, CreateView):  # cambia
    model = Libro
    fields = ["titulo", "autor", "precio", "portada", "muestra"]
    template_name = "libros/nuevo_libro.html"
    permission_required = "libros.add_libro"  # nuevo

    def test_func(self):
        return self.request.user.is_staff

    def form_valid(self, form):
        response = super().form_valid(form)
        invalidar_cache_lista_libros()
        return response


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


class VistaBusqueda(ListView):  # nuevo
    context_object_name = "libros"
    template_name = "libros/busqueda.html"
    paginate_by = 10

    def get_queryset(self):
        self.consulta = self.request.GET.get("q", "").strip()
        self.precio_maximo = None
        maximo = self.request.GET.get("max", "").strip()
        if maximo:
            try:
                precio_maximo = Decimal(maximo)
            except InvalidOperation:
                pass
            else:
                if precio_maximo.is_finite() and precio_maximo >= 0:
                    self.precio_maximo = precio_maximo

        promedio_resenas = (
            Resena.objects.filter(libro_id=OuterRef("pk"))
            .order_by()
            .values("libro_id")
            .annotate(promedio=Avg("calificacion"))
            .values("promedio")[:1]
        )
        queryset = Libro.objects.annotate(promedio=Subquery(promedio_resenas))
        if self.consulta:
            queryset = queryset.alias(
                vector_busqueda=SearchVector(
                    "titulo",
                    "autor",
                    "resenas__comentario",
                    config="spanish",
                )
            ).filter(
                vector_busqueda=SearchQuery(
                    self.consulta,
                    config="spanish",
                    search_type="plain",
                )
            ).distinct()
        elif self.precio_maximo is None:
            return queryset.none()

        if self.precio_maximo is not None:
            queryset = queryset.filter(precio__lte=self.precio_maximo)

        return queryset.order_by("titulo", "pk")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["consulta"] = self.consulta
        context["precio_maximo"] = self.precio_maximo
        context["buscar_por_precio"] = self.precio_maximo is not None
        return context


def datos_de_resenas(libro):  # nuevo
    return {
        "resenas": libro.resenas.select_related("autor"),
        "estadisticas": libro.resenas.aggregate(
            promedio=Avg("calificacion"), total=Count("id")
        ),
    }


def invalidar_cache_lista_libros():
    cache.delete(make_template_fragment_key("lista_libros"))
    cantidad_paginas = Paginator(
        Libro.objects.all(), VistaListaLibros.paginate_by
    ).num_pages
    for numero_pagina in range(1, cantidad_paginas + 1):
        cache.delete(
            make_template_fragment_key("lista_libros", [numero_pagina])
        )
