from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("cam_app", "0004_detectionlog")]

    operations = [
        migrations.AlterField(
            model_name="detectionlog",
            name="message",
            field=models.TextField(verbose_name="日志内容"),
        ),
    ]
