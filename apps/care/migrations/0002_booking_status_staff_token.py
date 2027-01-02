from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("care", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="booking",
            name="status",
            field=models.SmallIntegerField(default=0, verbose_name="履约状态（0待派单1已派单2已打卡3已完成4已确认）"),
        ),
        migrations.AddField(
            model_name="booking",
            name="checkin_time",
            field=models.PositiveIntegerField(default=0, verbose_name="打卡时间"),
        ),
        migrations.AddField(
            model_name="booking",
            name="checkin_lat",
            field=models.DecimalField(decimal_places=6, default=0, max_digits=9, verbose_name="打卡纬度"),
        ),
        migrations.AddField(
            model_name="booking",
            name="checkin_lng",
            field=models.DecimalField(decimal_places=6, default=0, max_digits=9, verbose_name="打卡经度"),
        ),
        migrations.AddField(
            model_name="booking",
            name="checkin_note",
            field=models.CharField(default="", max_length=120, verbose_name="打卡备注"),
        ),
        migrations.AddField(
            model_name="booking",
            name="upd_time",
            field=models.PositiveIntegerField(default=0, verbose_name="更新时间"),
        ),
        migrations.AddField(
            model_name="staff",
            name="phone",
            field=models.CharField(default="", max_length=32, verbose_name="联系电话（服务人员端登录用）"),
        ),
        migrations.AddField(
            model_name="staff",
            name="token",
            field=models.CharField(default="", max_length=64, verbose_name="登录令牌（服务人员端）"),
        ),
    ]