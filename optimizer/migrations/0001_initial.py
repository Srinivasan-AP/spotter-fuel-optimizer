from django.db import migrations, models
class Migration(migrations.Migration):
    initial=True
    dependencies=[]
    operations=[
        migrations.CreateModel(name="Place",fields=[("id",models.BigAutoField(auto_created=True,primary_key=True,serialize=False,verbose_name="ID")),("name",models.CharField(max_length=120)),("state",models.CharField(max_length=2)),("latitude",models.FloatField()),("longitude",models.FloatField())]),
        migrations.CreateModel(name="Station",fields=[("station_id",models.BigIntegerField(primary_key=True,serialize=False)),("name",models.CharField(max_length=255)),("city",models.CharField(max_length=120)),("state",models.CharField(max_length=2)),("price",models.DecimalField(decimal_places=5,max_digits=10)),("latitude",models.FloatField(blank=True,null=True)),("longitude",models.FloatField(blank=True,null=True)),("geo_precision",models.CharField(default="census_place_internal_point",max_length=32))]),
        migrations.AddConstraint(model_name="place",constraint=models.UniqueConstraint(fields=("name","state","latitude","longitude"),name="unique_place_point")),
        migrations.AddIndex(model_name="place",index=models.Index(fields=["state","name"],name="optimizer_p_state_3067dc_idx")),
        migrations.AddIndex(model_name="station",index=models.Index(fields=["state","city"],name="optimizer_s_state_572adc_idx")),
    ]
