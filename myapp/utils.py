import os
import random
import string
from functools import wraps
from django.conf import settings
from django.contrib import messages
from django.core.mail import send_mail
from django.shortcuts import redirect
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

from .models import Notification, USER

ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
MAX_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
FREE_SHIPPING_THRESHOLD = 5000
STANDARD_SHIPPING_CHARGE = 199


def get_logged_in_user(request):
    """Return the active USER instance for the current session, or None."""
    user_id = request.session.get('user_id')
    email = request.session.get('email')
    if user_id:
        user = USER.objects.filter(pk=user_id, is_active=True).first()
        if user:
            return user
    if email:
        user = USER.objects.filter(email=email, is_active=True).first()
        if user:
            request.session['user_id'] = user.pk
            return user
    return None


def login_user_session(request, user):
    """Safely populate session after verifying credentials."""
    request.session.cycle_key()
    request.session['user_id'] = user.pk
    request.session['email'] = user.email
    request.session['name'] = user.name
    request.session['usertype'] = user.usertype
    request.session['profile'] = user.profile_url


def login_required_custom(view_func):
    """Require an authenticated active USER session."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user = get_logged_in_user(request)
        if not user:
            messages.warning(request, 'Please log in to continue.')
            return redirect('login')
        request.furni_user = user
        return view_func(request, *args, **kwargs)
    return wrapper


def seller_required(view_func):
    """Require an authenticated Seller account."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user = get_logged_in_user(request)
        if not user:
            messages.warning(request, 'Please log in with a seller account.')
            return redirect('login')
        if not user.is_seller:
            messages.error(request, 'Access denied. Seller account required.')
            return redirect('index')
        request.furni_user = user
        return view_func(request, *args, **kwargs)
    return wrapper


def customer_required(view_func):
    """Require an authenticated Customer account."""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        user = get_logged_in_user(request)
        if not user:
            messages.warning(request, 'Please log in to continue.')
            return redirect('login')
        if not user.is_customer:
            messages.error(request, 'This feature is available for customer accounts.')
            return redirect('sindex')
        request.furni_user = user
        return view_func(request, *args, **kwargs)
    return wrapper


def validate_image_file(uploaded_file):
    """Validate uploaded image extension, size, and real image integrity via Pillow."""
    if not uploaded_file:
        return False, 'No file selected.'

    if uploaded_file.size > MAX_IMAGE_SIZE_BYTES:
        return False, 'Image file size must be 5 MB or less.'

    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return False, 'Only JPG, JPEG, PNG, and WEBP image files are allowed.'

    try:
        img = Image.open(uploaded_file)
        img.verify()
        uploaded_file.seek(0)
    except (UnidentifiedImageError, OSError, ValueError):
        return False, 'Uploaded file is not a valid image.'

    return True, None


def calculate_shipping(subtotal):
    """Server-side shipping charge calculation."""
    if subtotal <= 0:
        return 0
    if subtotal >= FREE_SHIPPING_THRESHOLD:
        return 0
    return STANDARD_SHIPPING_CHARGE


def generate_order_number():
    """Generate a readable unique order number."""
    date_part = timezone.now().strftime('%Y%m%d')
    rand_part = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f'FRN-{date_part}-{rand_part}'


def create_and_send_notification(user, title, message, order=None):
    """Persist an in-app notification and best-effort send an email."""
    notif = Notification.objects.create(
        user=user,
        order=order,
        title=title,
        message=message,
    )
    try:
        send_mail(
            subject=f'[Furni] {title}',
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=True,
        )
    except Exception:
        # Never block core order workflow if email delivery fails
        pass
    return notif
