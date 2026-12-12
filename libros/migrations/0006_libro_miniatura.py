from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.db import migrations, models
from PIL import Image


def generar_miniaturas(apps, schema_editor):
    Libro = apps.get_model("libros", "Libro")
    base_datos = schema_editor.connection.alias
    libros = (
        Libro.objects.using(base_datos)
        .exclude(portada="")
        .iterator()
    )
    for libro in libros:
        with libro.portada.open("rb") as archivo:
            with Image.open(archivo) as imagen:
                formato = imagen.format or "JPEG"
                imagen.thumbnail((40, 60))
                contenido = BytesIO()
                imagen.save(contenido, format=formato)
        libro.miniatura.save(
            Path(libro.portada.name).name,
            ContentFile(contenido.getvalue()),
            save=False,
        )
        libro.save(using=base_datos, update_fields=["miniatura"])


class Migration(migrations.Migration):

    dependencies = [
        ('libros', '0005_unaccent'),
    ]

    operations = [
        migrations.AddField(
            model_name='libro',
            name='miniatura',
            field=models.ImageField(blank=True, upload_to='portadas/miniaturas/'),
        ),
        migrations.RunPython(generar_miniaturas, migrations.RunPython.noop),
    ]
