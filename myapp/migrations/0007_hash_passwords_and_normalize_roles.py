from django.contrib.auth.hashers import identify_hasher, make_password
from django.db import migrations


def hash_passwords_and_normalize_roles(apps, schema_editor):
    USER = apps.get_model('myapp', 'USER')
    Product = apps.get_model('myapp', 'Product')

    for user in USER.objects.all():
        changed = False
        # Hash password if it is currently stored in plaintext
        raw_pw = user.password or ''
        try:
            identify_hasher(raw_pw)
        except ValueError:
            user.password = make_password(raw_pw)
            changed = True

        # Normalize usertype casing
        normalized_role = (user.usertype or 'customer').strip().lower()
        if normalized_role not in ('customer', 'seller'):
            normalized_role = 'customer'
        if user.usertype != normalized_role:
            user.usertype = normalized_role
            changed = True

        # Strip accidental whitespace in user name
        cleaned_name = (user.name or '').strip()
        if cleaned_name and user.name != cleaned_name:
            user.name = cleaned_name
            changed = True

        if changed:
            user.save(update_fields=['password', 'usertype', 'name'])

    for product in Product.objects.all():
        cleaned_pname = (product.pname or '').strip()
        cleaned_cat = (product.pcategory or '').strip().lower()
        changed = False
        if cleaned_pname and product.pname != cleaned_pname:
            product.pname = cleaned_pname
            changed = True
        if cleaned_cat and product.pcategory != cleaned_cat:
            product.pcategory = cleaned_cat
            changed = True
        if changed:
            product.save(update_fields=['pname', 'pcategory'])


def reverse_noop(apps, schema_editor):
    # Hashed passwords cannot (and should not) be reversed to plaintext.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('myapp', '0006_address_notification_order_orderitem_payment_review_and_more'),
    ]

    operations = [
        migrations.RunPython(hash_passwords_and_normalize_roles, reverse_noop),
    ]
