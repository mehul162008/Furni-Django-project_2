import hashlib
import random
import re
import time
import uuid

from django.conf import settings
from django.contrib import messages
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from .models import (
    Address,
    Notification,
    Order,
    OrderItem,
    Payment,
    Product,
    Review,
    USER,
    Wishlist,
    cart as CartModel,
)
from .utils import (
    FREE_SHIPPING_THRESHOLD,
    calculate_shipping,
    create_and_send_notification,
    customer_required,
    generate_order_number,
    get_logged_in_user,
    login_required_custom,
    login_user_session,
    seller_required,
    validate_image_file,
)


OTP_EXPIRY_SECONDS = 300  # 5 minutes


def _hash_otp(otp_str):
    return hashlib.sha256(f'{settings.SECRET_KEY}:{otp_str}'.encode()).hexdigest()


def _parse_positive_int(raw_value, field_name='Value', min_val=1, max_val=10_000_000):
    """Safely parse a bounded positive integer from POST/GET data."""
    try:
        val = int(str(raw_value).strip())
    except (TypeError, ValueError):
        return None, f'{field_name} must be a valid whole number.'
    if val < min_val:
        return None, f'{field_name} must be at least {min_val}.'
    if val > max_val:
        return None, f'{field_name} cannot exceed {max_val}.'
    return val, None


def _is_valid_mobile(raw_mobile):
    digits = re.sub(r'\D', '', str(raw_mobile or ''))
    if not (7 <= len(digits) <= 15):
        return None
    return int(digits)


def _sync_order_status_from_items(order):
    """Keep parent Order.status consistent with its OrderItems' fulfillment statuses."""
    item_statuses = list(order.items.values_list('item_status', flat=True))
    if not item_statuses:
        return

    status_rank = {
        'pending': 0,
        'confirmed': 1,
        'processing': 2,
        'shipped': 3,
        'out_for_delivery': 4,
        'delivered': 5,
    }

    if all(s == 'cancelled' for s in item_statuses):
        new_status = 'cancelled'
    else:
        active = [s for s in item_statuses if s != 'cancelled']
        if all(s == 'delivered' for s in active):
            new_status = 'delivered'
        else:
            # Lowest active fulfillment stage reflects overall order progress
            new_status = min(active, key=lambda s: status_rank.get(s, 0))

    if order.status != new_status:
        order.status = new_status
        order.save(update_fields=['status', 'updated_at'])


# ---------------------------------------------------------------------------
# PUBLIC PAGES
# ---------------------------------------------------------------------------

def index(request):
    featured_products = (
        Product.objects.filter(is_active=True, user__seller_status='approved', user__is_active=True)
        .select_related('user')
        .order_by('-created_at', '-id')[:4]
    )
    popular_products = (
        Product.objects.filter(is_active=True, user__seller_status='approved', user__is_active=True)
        .select_related('user')
        .order_by('-stock', 'pprice')[:3]
    )
    categories = Product.category
    return render(
        request,
        'index.html',
        {
            'featured_products': featured_products,
            'popular_products': popular_products,
            'categories': categories,
        },
    )


def about(request):
    stats = {
        'products_count': Product.objects.filter(is_active=True).count(),
        'sellers_count': USER.objects.filter(usertype='seller', seller_status='approved', is_active=True).count(),
        'orders_count': Order.objects.count(),
    }
    return render(request, 'about.html', {'stats': stats})


def services(request):
    featured_products = Product.objects.filter(is_active=True).order_by('-created_at')[:3]
    return render(request, 'services.html', {'featured_products': featured_products})


def blog(request):
    return render(request, 'blog.html')


# ---------------------------------------------------------------------------
# AUTHENTICATION & PASSWORD RESET
# ---------------------------------------------------------------------------

@never_cache
def signup(request):
    if get_logged_in_user(request):
        user = get_logged_in_user(request)
        return redirect('sindex' if user.is_seller else 'index')

    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()
        email = (request.POST.get('email') or '').strip().lower()
        raw_mobile = (request.POST.get('mobile') or '').strip()
        password = request.POST.get('password') or ''
        cpassword = request.POST.get('cpassword') or ''
        usertype = (request.POST.get('usertype') or 'customer').strip().lower()
        business_name = (request.POST.get('business_name') or '').strip()
        profile_file = request.FILES.get('profile')

        form_data = {
            'name': name,
            'email': email,
            'mobile': raw_mobile,
            'usertype': usertype,
            'business_name': business_name,
        }

        if usertype not in ('customer', 'seller'):
            return render(
                request,
                'signup.html',
                {'msg': 'Please select a valid account type (Customer or Seller).', 'form_data': form_data},
            )

        if not name or len(name) < 2:
            return render(
                request,
                'signup.html',
                {'msg': 'Please enter your full name (at least 2 characters).', 'form_data': form_data},
            )

        if not email or '@' not in email or '.' not in email.split('@')[-1]:
            return render(
                request,
                'signup.html',
                {'msg': 'Please enter a valid email address.', 'form_data': form_data},
            )

        mobile = _is_valid_mobile(raw_mobile)
        if not mobile:
            return render(
                request,
                'signup.html',
                {'msg': 'Please enter a valid mobile number (7 to 15 digits).', 'form_data': form_data},
            )

        if len(password) < 6:
            return render(
                request,
                'signup.html',
                {'msg': 'Password must be at least 6 characters long.', 'form_data': form_data},
            )

        if password != cpassword:
            return render(
                request,
                'signup.html',
                {'msg': 'Password and confirm password do not match.', 'form_data': form_data},
            )

        if USER.objects.filter(email=email).exists():
            return render(
                request,
                'signup.html',
                {'msg': 'An account with this email already exists.', 'form_data': form_data},
            )

        if USER.objects.filter(mobile=mobile).exists():
            return render(
                request,
                'signup.html',
                {'msg': 'An account with this mobile number already exists.', 'form_data': form_data},
            )

        if profile_file:
            valid, err = validate_image_file(profile_file)
            if not valid:
                return render(request, 'signup.html', {'msg': err, 'form_data': form_data})

        if usertype == 'seller' and not business_name:
            business_name = f"{name}'s Furniture Store"

        new_user = USER(
            name=name,
            email=email,
            mobile=mobile,
            usertype=usertype,
            business_name=business_name if usertype == 'seller' else '',
            seller_status='approved',
            is_active=True,
        )
        new_user.set_password(password)
        if profile_file:
            new_user.profile = profile_file

        try:
            new_user.save()
        except IntegrityError:
            return render(
                request,
                'signup.html',
                {'msg': 'Email or mobile number is already registered.', 'form_data': form_data},
            )

        messages.success(request, 'Account created successfully! Please log in.')
        return redirect('login')

    return render(request, 'signup.html')


@never_cache
def login(request):
    if get_logged_in_user(request):
        user = get_logged_in_user(request)
        return redirect('sindex' if user.is_seller else 'index')

    if request.method == 'POST':
        email = (request.POST.get('email') or '').strip().lower()
        password = request.POST.get('password') or ''

        if not email or not password:
            return render(
                request,
                'login.html',
                {'msg': 'Please enter both email and password.', 'email': email},
            )

        user = USER.objects.filter(email=email).first()
        if not user or not user.check_password(password):
            return render(
                request,
                'login.html',
                {'msg': 'Invalid email or password.', 'email': email},
            )

        if not user.is_active:
            return render(
                request,
                'login.html',
                {'msg': 'Your account has been deactivated. Please contact support.', 'email': email},
            )

        login_user_session(request, user)
        messages.success(request, f'Welcome back, {user.name}!')
        if user.is_seller:
            return redirect('sindex')
        return redirect('index')

    return render(request, 'login.html')


def logout(request):
    request.session.flush()
    messages.info(request, 'You have been logged out safely.')
    return redirect('login')


@never_cache
def fpass(request):
    if request.method == 'POST':
        email = (request.POST.get('email') or '').strip().lower()
        if not email:
            return render(request, 'fpass.html', {'msg': 'Please enter your registered email.'})

        user = USER.objects.filter(email=email, is_active=True).first()
        if not user:
            return render(
                request,
                'fpass.html',
                {'msg': 'No active account found with that email address.'},
            )

        otp_code = f'{random.randint(100000, 999999)}'
        request.session['reset_email'] = user.email
        request.session['reset_otp_hash'] = _hash_otp(otp_code)
        request.session['reset_otp_expires'] = int(time.time()) + OTP_EXPIRY_SECONDS
        request.session['reset_otp_verified'] = False

        subject = 'Furni - Password Reset OTP'
        message = (
            f'Hello {user.name},\n\n'
            f'We received a request to reset your Furni account password.\n'
            f'Your One-Time Password (OTP) is: {otp_code}\n\n'
            f'This OTP is valid for 5 minutes.\n'
            f'If you did not request this, please ignore this email.\n\n'
            f'Thank you,\nTeam Furni'
        )
        email_sent = False
        try:
            send_mail(
                subject,
                message,
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=False,
            )
            email_sent = True
        except Exception:
            email_sent = False

        if email_sent:
            if 'console' in settings.EMAIL_BACKEND.lower():
                messages.info(
                    request,
                    'A 6-digit OTP has been generated and sent via the configured local email backend.',
                )
            else:
                messages.success(
                    request,
                    'A 6-digit OTP has been sent to your email address.',
                )
            return redirect('otp')

        messages.error(
            request,
            'Could not send the OTP email right now. Please try again later.',
        )
        return render(
            request,
            'fpass.html',
            {'msg': 'Could not send the OTP email right now. Please try again later.'},
        )

    return render(request, 'fpass.html')


@never_cache
def otp(request):
    reset_email = request.session.get('reset_email')
    reset_otp_hash = request.session.get('reset_otp_hash')
    reset_otp_expires = request.session.get('reset_otp_expires', 0)

    if not reset_email or not reset_otp_hash:
        messages.warning(request, 'Please request an OTP first.')
        return redirect('fpass')

    if request.method == 'POST':
        if int(time.time()) > int(reset_otp_expires):
            for key in ('reset_otp_hash', 'reset_otp_expires', 'reset_otp_verified'):
                request.session.pop(key, None)
            messages.error(request, 'Your OTP has expired. Please request a new one.')
            return redirect('fpass')

        uotp = (request.POST.get('uotp') or '').strip()
        if not uotp.isdigit():
            return render(request, 'otp.html', {'msg': 'Please enter a valid numeric OTP.'})

        if _hash_otp(uotp) == reset_otp_hash:
            request.session.pop('reset_otp_hash', None)
            request.session.pop('reset_otp_expires', None)
            request.session['reset_otp_verified'] = True
            messages.success(request, 'OTP verified. Please set your new password.')
            return redirect('newpass')

        return render(request, 'otp.html', {'msg': 'Invalid OTP. Please try again.'})

    return render(request, 'otp.html')


@never_cache
def newpass(request):
    reset_email = request.session.get('reset_email')
    reset_verified = request.session.get('reset_otp_verified', False)

    # Strictly enforce OTP verification before allowing password reset
    if not reset_email or not reset_verified:
        messages.error(request, 'Unauthorized password reset attempt. Please verify OTP first.')
        return redirect('fpass')

    if request.method == 'POST':
        npassword = request.POST.get('npassword') or ''
        cnpassword = request.POST.get('cnpassword') or ''

        if len(npassword) < 6:
            return render(
                request,
                'newpass.html',
                {'msg': 'New password must be at least 6 characters long.'},
            )

        if npassword != cnpassword:
            return render(
                request,
                'newpass.html',
                {'msg': 'Password and confirm password do not match.'},
            )

        user = USER.objects.filter(email=reset_email, is_active=True).first()
        if not user:
            messages.error(request, 'Account not found.')
            return redirect('fpass')

        user.set_password(npassword)
        user.save(update_fields=['password'])

        for key in ('reset_email', 'reset_otp_hash', 'reset_otp_expires', 'reset_otp_verified'):
            request.session.pop(key, None)

        messages.success(request, 'Password updated successfully! Please log in.')
        return redirect('login')

    return render(request, 'newpass.html')


# ---------------------------------------------------------------------------
# USER PROFILE & ADDRESSES
# ---------------------------------------------------------------------------

@login_required_custom
@never_cache
def uprofile(request):
    user = request.furni_user
    if request.method == 'POST':
        name = (request.POST.get('name') or '').strip()
        raw_mobile = (request.POST.get('mobile') or '').strip()
        business_name = (request.POST.get('business_name') or '').strip()
        business_address = (request.POST.get('business_address') or '').strip()
        business_phone = (request.POST.get('business_phone') or '').strip()
        profile_file = request.FILES.get('profile')

        template = 'suprofile.html' if user.is_seller else 'uprofile.html'
        addresses = Address.objects.filter(user=user)

        if not name or len(name) < 2:
            return render(
                request,
                template,
                {'user': user, 'addresses': addresses, 'msg': 'Name must be at least 2 characters.'},
            )

        mobile = _is_valid_mobile(raw_mobile)
        if not mobile:
            return render(
                request,
                template,
                {'user': user, 'addresses': addresses, 'msg': 'Please enter a valid mobile number.'},
            )

        if USER.objects.exclude(pk=user.pk).filter(mobile=mobile).exists():
            return render(
                request,
                template,
                {'user': user, 'addresses': addresses, 'msg': 'This mobile number is already in use.'},
            )

        if profile_file:
            valid, err = validate_image_file(profile_file)
            if not valid:
                return render(
                    request,
                    template,
                    {'user': user, 'addresses': addresses, 'msg': err},
                )
            user.profile = profile_file

        user.name = name
        user.mobile = mobile
        if user.is_seller:
            user.business_name = business_name
            user.business_address = business_address
            user.business_phone = business_phone
        user.save()

        request.session['name'] = user.name
        request.session['profile'] = user.profile_url
        messages.success(request, 'Profile updated successfully!')
        return redirect('uprofile')

    addresses = Address.objects.filter(user=user)
    template = 'suprofile.html' if user.is_seller else 'uprofile.html'
    return render(request, template, {'user': user, 'addresses': addresses})


@login_required_custom
@require_POST
def change_password(request):
    user = request.furni_user
    current_pw = request.POST.get('current_password') or ''
    new_pw = request.POST.get('new_password') or ''
    confirm_pw = request.POST.get('confirm_password') or ''

    if not user.check_password(current_pw):
        messages.error(request, 'Current password is incorrect.')
        return redirect('uprofile')

    if len(new_pw) < 6:
        messages.error(request, 'New password must be at least 6 characters long.')
        return redirect('uprofile')

    if new_pw != confirm_pw:
        messages.error(request, 'New password and confirmation do not match.')
        return redirect('uprofile')

    user.set_password(new_pw)
    user.save(update_fields=['password'])
    messages.success(request, 'Your password has been changed securely.')
    return redirect('uprofile')


@login_required_custom
@require_POST
def manage_addresses(request):
    user = request.furni_user
    full_name = (request.POST.get('full_name') or '').strip()
    phone = (request.POST.get('phone') or '').strip()
    address_line1 = (request.POST.get('address_line1') or '').strip()
    address_line2 = (request.POST.get('address_line2') or '').strip()
    city = (request.POST.get('city') or '').strip()
    state = (request.POST.get('state') or '').strip()
    postal_code = (request.POST.get('postal_code') or '').strip()
    country = (request.POST.get('country') or 'India').strip() or 'India'
    is_default = request.POST.get('is_default') == 'on'

    if not all([full_name, phone, address_line1, city, state, postal_code]):
        messages.error(request, 'Please fill in all required address fields.')
        next_url = request.POST.get('next')
        return redirect('checkout' if next_url == 'checkout' else 'uprofile')

    if not _is_valid_mobile(phone):
        messages.error(request, 'Please enter a valid contact phone number.')
        next_url = request.POST.get('next')
        return redirect('checkout' if next_url == 'checkout' else 'uprofile')

    with transaction.atomic():
        has_any = Address.objects.filter(user=user).exists()
        if is_default or not has_any:
            Address.objects.filter(user=user).update(is_default=False)
            is_default = True
        Address.objects.create(
            user=user,
            full_name=full_name,
            phone=phone,
            address_line1=address_line1,
            address_line2=address_line2,
            city=city,
            state=state,
            postal_code=postal_code,
            country=country,
            is_default=is_default,
        )

    messages.success(request, 'Delivery address saved.')
    next_url = request.POST.get('next')
    return redirect('checkout' if next_url == 'checkout' else 'uprofile')


@login_required_custom
@require_POST
def delete_address(request, pk):
    user = request.furni_user
    addr = get_object_or_404(Address, pk=pk, user=user)
    was_default = addr.is_default
    addr.delete()
    if was_default:
        replacement = Address.objects.filter(user=user).first()
        if replacement:
            replacement.is_default = True
            replacement.save(update_fields=['is_default'])
    messages.info(request, 'Address removed.')
    return redirect('uprofile')


@login_required_custom
@require_POST
def set_default_address(request, pk):
    user = request.furni_user
    addr = get_object_or_404(Address, pk=pk, user=user)
    with transaction.atomic():
        Address.objects.filter(user=user).update(is_default=False)
        addr.is_default = True
        addr.save(update_fields=['is_default'])
    messages.success(request, 'Default delivery address updated.')
    return redirect('uprofile')


# ---------------------------------------------------------------------------
# PRODUCT DISCOVERY, DETAIL & REVIEWS
# ---------------------------------------------------------------------------

@never_cache
def shop(request):
    products = Product.objects.filter(
        is_active=True, user__seller_status='approved', user__is_active=True
    ).select_related('user').annotate(avg_rating=Avg('reviews__rating'), rev_count=Count('reviews'))

    query = (request.GET.get('q') or '').strip()
    selected_category = (request.GET.get('category') or '').strip().lower()
    min_price_raw = (request.GET.get('min_price') or '').strip()
    max_price_raw = (request.GET.get('max_price') or '').strip()
    sort_by = (request.GET.get('sort') or 'newest').strip()
    in_stock_only = request.GET.get('in_stock') == '1'

    if query:
        products = products.filter(
            Q(pname__icontains=query)
            | Q(pdesc__icontains=query)
            | Q(pcategory__icontains=query)
            | Q(material__icontains=query)
        )

    valid_categories = {c[0] for c in Product.category}
    if selected_category in valid_categories:
        products = products.filter(pcategory=selected_category)
    else:
        selected_category = ''

    if min_price_raw:
        try:
            min_price = max(0, int(min_price_raw))
            products = products.filter(pprice__gte=min_price)
        except ValueError:
            min_price_raw = ''

    if max_price_raw:
        try:
            max_price = max(0, int(max_price_raw))
            products = products.filter(pprice__lte=max_price)
        except ValueError:
            max_price_raw = ''

    if in_stock_only:
        products = products.filter(stock__gt=0)

    sort_map = {
        'newest': ('-created_at', '-id'),
        'price_asc': ('pprice', '-id'),
        'price_desc': ('-pprice', '-id'),
        'name_asc': ('pname',),
    }
    products = products.order_by(*sort_map.get(sort_by, ('-created_at', '-id')))

    user = get_logged_in_user(request)
    wishlisted_ids = set()
    if user:
        wishlisted_ids = set(
            Wishlist.objects.filter(user=user).values_list('product_id', flat=True)
        )

    return render(
        request,
        'shop.html',
        {
            'product': products,
            'categories': Product.category,
            'selected_category': selected_category,
            'query': query,
            'min_price': min_price_raw,
            'max_price': max_price_raw,
            'sort_by': sort_by,
            'in_stock_only': in_stock_only,
            'wishlisted_ids': wishlisted_ids,
        },
    )


@never_cache
def product_detail(request, pk):
    product = get_object_or_404(
        Product.objects.select_related('user'),
        pk=pk,
        is_active=True,
        user__seller_status='approved',
        user__is_active=True,
    )
    reviews = product.reviews.select_related('user').all()
    avg_rating = reviews.aggregate(avg=Avg('rating'))['avg']
    avg_rating = round(avg_rating, 1) if avg_rating is not None else 0

    related_products = (
        Product.objects.filter(
            pcategory=product.pcategory,
            is_active=True,
            user__seller_status='approved',
            user__is_active=True,
        )
        .exclude(pk=product.pk)
        .order_by('-created_at')[:4]
    )

    user = get_logged_in_user(request)
    in_wishlist = False
    can_review = False
    user_review = None

    if user:
        in_wishlist = Wishlist.objects.filter(user=user, product=product).exists()
        user_review = Review.objects.filter(user=user, product=product).first()
        if user.is_customer and not user_review:
            has_purchased = OrderItem.objects.filter(
                order__user=user,
                product=product,
            ).filter(
                Q(order__status__in=('confirmed', 'processing', 'shipped', 'out_for_delivery', 'delivered'))
                | Q(order__payment_status='paid')
            ).exclude(order__status='cancelled').exists()
            can_review = has_purchased

    return render(
        request,
        'product_detail.html',
        {
            'product': product,
            'reviews': reviews,
            'avg_rating': avg_rating,
            'review_count': reviews.count(),
            'related_products': related_products,
            'in_wishlist': in_wishlist,
            'can_review': can_review,
            'user_review': user_review,
        },
    )


@customer_required
@require_POST
def add_review(request, pk):
    user = request.furni_user
    product = get_object_or_404(Product, pk=pk, is_active=True)

    eligible_order_item = (
        OrderItem.objects.select_related('order')
        .filter(order__user=user, product=product)
        .filter(
            Q(order__status__in=('confirmed', 'processing', 'shipped', 'out_for_delivery', 'delivered'))
            | Q(order__payment_status='paid')
        )
        .exclude(order__status='cancelled')
        .order_by('-id')
        .first()
    )
    if not eligible_order_item:
        messages.error(request, 'Only verified purchasers can review this product.')
        return redirect('product_detail', pk=product.pk)

    if Review.objects.filter(user=user, product=product).exists():
        messages.info(request, 'You have already reviewed this product.')
        return redirect('product_detail', pk=product.pk)

    rating, err = _parse_positive_int(request.POST.get('rating'), 'Rating', min_val=1, max_val=5)
    comment = (request.POST.get('comment') or '').strip()

    if err:
        messages.error(request, err)
        return redirect('product_detail', pk=product.pk)
    if len(comment) < 5:
        messages.error(request, 'Please write a short review (at least 5 characters).')
        return redirect('product_detail', pk=product.pk)

    Review.objects.create(
        product=product,
        user=user,
        order=eligible_order_item.order,
        rating=rating,
        comment=comment,
        is_verified_purchase=True,
    )
    messages.success(request, 'Thank you! Your verified review has been published.')
    return redirect('product_detail', pk=product.pk)


# ---------------------------------------------------------------------------
# WISHLIST
# ---------------------------------------------------------------------------

@customer_required
@never_cache
def wishlist(request):
    user = request.furni_user
    wishlist_data = Wishlist.objects.filter(user=user).select_related('product', 'product__user')
    return render(request, 'wishlist.html', {'Wishlist': wishlist_data})


@customer_required
@require_POST
def addwhis(request, pk):
    user = request.furni_user
    product = get_object_or_404(Product, pk=pk, is_active=True)

    obj, created = Wishlist.objects.get_or_create(user=user, product=product)
    if created:
        messages.success(request, f'"{product.pname}" added to your wishlist.')
    else:
        messages.info(request, f'"{product.pname}" is already in your wishlist.')

    next_url = request.POST.get('next')
    if next_url == 'product':
        return redirect('product_detail', pk=product.pk)
    if next_url == 'shop':
        return redirect('shop')
    return redirect('wishlist')


@customer_required
@require_POST
def dwhis(request, pk):
    user = request.furni_user
    item = get_object_or_404(Wishlist, pk=pk, user=user)
    name = item.product.pname
    item.delete()
    messages.info(request, f'"{name}" removed from your wishlist.')
    return redirect('wishlist')


@customer_required
@require_POST
def move_to_cart(request, pk):
    user = request.furni_user
    wish_item = get_object_or_404(Wishlist.objects.select_related('product'), pk=pk, user=user)
    product = wish_item.product

    if not product.in_stock:
        messages.error(request, f'"{product.pname}" is currently out of stock.')
        return redirect('wishlist')

    with transaction.atomic():
        cart_item, created = CartModel.objects.get_or_create(
            user=user,
            product=product,
            payment=False,
            defaults={'qty': 1, 'price': product.pprice},
        )
        if not created:
            if cart_item.qty + 1 > product.stock:
                messages.warning(
                    request,
                    f'Only {product.stock} unit(s) of "{product.pname}" are available in stock.',
                )
                return redirect('cart')
            cart_item.qty += 1
            cart_item.price = product.pprice
            cart_item.save(update_fields=['qty', 'price'])
        wish_item.delete()

    messages.success(request, f'"{product.pname}" moved to your cart.')
    return redirect('cart')


# ---------------------------------------------------------------------------
# SHOPPING CART
# ---------------------------------------------------------------------------

@customer_required
@require_POST
def shopaddcart(request, pk):
    user = request.furni_user
    product = get_object_or_404(
        Product,
        pk=pk,
        is_active=True,
        user__seller_status='approved',
        user__is_active=True,
    )

    if not product.in_stock:
        messages.error(request, f'"{product.pname}" is currently out of stock.')
        return redirect('product_detail', pk=product.pk)

    qty, err = _parse_positive_int(request.POST.get('qty', 1), 'Quantity', min_val=1, max_val=99)
    if err:
        messages.error(request, err)
        return redirect('product_detail', pk=product.pk)

    with transaction.atomic():
        item, created = CartModel.objects.select_for_update().get_or_create(
            user=user,
            product=product,
            payment=False,
            defaults={'qty': min(qty, product.stock), 'price': product.pprice},
        )
        if not created:
            new_qty = item.qty + qty
            if new_qty > product.stock:
                messages.warning(
                    request,
                    f'Only {product.stock} unit(s) of "{product.pname}" available. Cart already has {item.qty}.',
                )
                return redirect('cart')
            item.qty = new_qty
            item.price = product.pprice
            item.save(update_fields=['qty', 'price'])
        elif qty > product.stock:
            messages.warning(
                request,
                f'Only {product.stock} unit(s) available. Added {product.stock} to your cart.',
            )

    messages.success(request, f'"{product.pname}" added to your cart.')
    next_url = request.POST.get('next')
    if next_url == 'shop':
        return redirect('shop')
    return redirect('cart')


@customer_required
@never_cache
def cart(request):
    user = request.furni_user
    items = list(CartModel.objects.filter(user=user, payment=False).select_related('product', 'product__user'))

    # Keep displayed unit price synced to current product price on server
    subtotal = 0
    has_stock_issue = False
    for item in items:
        if item.price != item.product.pprice:
            item.price = item.product.pprice
            item.save(update_fields=['price'])
        if not item.product.is_active or item.product.stock <= 0 or item.qty > item.product.stock:
            has_stock_issue = True
        subtotal += item.product.pprice * item.qty

    shipping_charge = calculate_shipping(subtotal)
    grand_total = subtotal + shipping_charge

    return render(
        request,
        'cart.html',
        {
            'Cart': items,
            'subtotal': subtotal,
            'shipping_charge': shipping_charge,
            'grand_total': grand_total,
            'free_shipping_threshold': FREE_SHIPPING_THRESHOLD,
            'has_stock_issue': has_stock_issue,
        },
    )


@customer_required
@require_POST
def update_cart(request, pk):
    user = request.furni_user
    item = get_object_or_404(CartModel.objects.select_related('product'), pk=pk, user=user, payment=False)

    qty, err = _parse_positive_int(request.POST.get('qty'), 'Quantity', min_val=1, max_val=99)
    if err:
        messages.error(request, err)
        return redirect('cart')

    if not item.product.in_stock:
        messages.error(request, f'"{item.product.pname}" is out of stock. Please remove it.')
        return redirect('cart')

    if qty > item.product.stock:
        messages.warning(
            request,
            f'Only {item.product.stock} unit(s) of "{item.product.pname}" are available.',
        )
        qty = item.product.stock

    item.qty = qty
    item.price = item.product.pprice
    item.save(update_fields=['qty', 'price'])
    messages.success(request, f'Updated quantity for "{item.product.pname}".')
    return redirect('cart')


@customer_required
@require_POST
def dcart(request, pk):
    user = request.furni_user
    item = get_object_or_404(CartModel, pk=pk, user=user, payment=False)
    name = item.product.pname
    item.delete()
    messages.info(request, f'"{name}" removed from your cart.')
    return redirect('cart')


# ---------------------------------------------------------------------------
# CHECKOUT, COD & DEMO PAYMENT
# ---------------------------------------------------------------------------

@customer_required
@never_cache
def checkout(request):
    user = request.furni_user
    cart_items = list(
        CartModel.objects.filter(user=user, payment=False).select_related('product', 'product__user')
    )
    if not cart_items:
        messages.warning(request, 'Your cart is empty. Add furniture before checking out.')
        return redirect('shop')

    addresses = Address.objects.filter(user=user)
    subtotal = sum(item.product.pprice * item.qty for item in cart_items)
    shipping_charge = calculate_shipping(subtotal)
    grand_total = subtotal + shipping_charge

    if request.method == 'POST':
        payment_method = (request.POST.get('payment_method') or '').strip()
        if payment_method not in ('cod', 'demo_online'):
            messages.error(request, 'Please choose a valid payment method.')
            return redirect('checkout')

        selected_address_id = (request.POST.get('address_id') or '').strip()
        order_notes = (request.POST.get('order_notes') or '').strip()[:500]

        if selected_address_id:
            addr = Address.objects.filter(pk=selected_address_id, user=user).first()
            if not addr:
                messages.error(request, 'Selected delivery address was not found.')
                return redirect('checkout')
            delivery_name = addr.full_name
            delivery_phone = addr.phone
            delivery_address = (
                f'{addr.address_line1}, {addr.address_line2}'
                if addr.address_line2
                else addr.address_line1
            )
            city = addr.city
            state = addr.state
            postal_code = addr.postal_code
            country = addr.country
        else:
            delivery_name = (request.POST.get('delivery_name') or '').strip()
            delivery_phone = (request.POST.get('delivery_phone') or '').strip()
            delivery_address = (request.POST.get('delivery_address') or '').strip()
            city = (request.POST.get('city') or '').strip()
            state = (request.POST.get('state') or '').strip()
            postal_code = (request.POST.get('postal_code') or '').strip()
            country = (request.POST.get('country') or 'India').strip() or 'India'

            if not all([delivery_name, delivery_phone, delivery_address, city, state, postal_code]):
                messages.error(request, 'Please select a saved address or complete all delivery fields.')
                return redirect('checkout')
            if not _is_valid_mobile(delivery_phone):
                messages.error(request, 'Please enter a valid delivery phone number.')
                return redirect('checkout')

            if request.POST.get('save_address') == 'on':
                has_any = Address.objects.filter(user=user).exists()
                Address.objects.create(
                    user=user,
                    full_name=delivery_name,
                    phone=delivery_phone,
                    address_line1=delivery_address,
                    city=city,
                    state=state,
                    postal_code=postal_code,
                    country=country,
                    is_default=not has_any,
                )

        # Atomic order creation & server-side stock/amount validation
        try:
            with transaction.atomic():
                locked_cart = list(
                    CartModel.objects.select_for_update()
                    .filter(user=user, payment=False)
                    .select_related('product')
                )
                if not locked_cart:
                    messages.warning(request, 'Your cart is already empty or processed.')
                    return redirect('order_history')

                product_ids = [ci.product_id for ci in locked_cart]
                locked_products = {
                    p.pk: p
                    for p in Product.objects.select_for_update().filter(pk__in=product_ids)
                }

                verified_subtotal = 0
                for ci in locked_cart:
                    prod = locked_products.get(ci.product_id)
                    if not prod or not prod.is_active:
                        raise ValueError(f'"{ci.product.pname}" is no longer available.')
                    if ci.qty <= 0:
                        raise ValueError(f'Invalid quantity for "{prod.pname}".')
                    if ci.qty > prod.stock:
                        raise ValueError(
                            f'Insufficient stock for "{prod.pname}". Only {prod.stock} left.'
                        )
                    verified_subtotal += prod.pprice * ci.qty

                verified_shipping = calculate_shipping(verified_subtotal)
                verified_grand_total = verified_subtotal + verified_shipping

                order_num = generate_order_number()
                while Order.objects.filter(order_number=order_num).exists():
                    order_num = generate_order_number()

                order = Order.objects.create(
                    order_number=order_num,
                    user=user,
                    delivery_name=delivery_name,
                    delivery_phone=delivery_phone,
                    delivery_email=user.email,
                    delivery_address=delivery_address,
                    city=city,
                    state=state,
                    postal_code=postal_code,
                    country=country,
                    order_notes=order_notes,
                    subtotal=verified_subtotal,
                    shipping_charge=verified_shipping,
                    grand_total=verified_grand_total,
                    status='pending',
                    payment_method=payment_method,
                    payment_status='pending',
                    stock_reduced=(payment_method == 'cod'),
                )

                for ci in locked_cart:
                    prod = locked_products[ci.product_id]
                    line_total = prod.pprice * ci.qty
                    OrderItem.objects.create(
                        order=order,
                        product=prod,
                        seller=prod.user,
                        product_name=prod.pname,
                        product_category=prod.pcategory,
                        unit_price=prod.pprice,
                        qty=ci.qty,
                        line_total=line_total,
                        item_status='pending',
                    )
                    if payment_method == 'cod':
                        prod.stock -= ci.qty
                        prod.save(update_fields=['stock'])

                is_demo = payment_method == 'demo_online'
                Payment.objects.create(
                    order=order,
                    method=payment_method,
                    amount=verified_grand_total,
                    status='pending',
                    is_demo=is_demo,
                    notes=(
                        'Simulated demo online payment initiated (no real money charged).'
                        if is_demo
                        else 'Cash on Delivery selected. Payment due on delivery.'
                    ),
                )

                # Clear processed cart items
                CartModel.objects.filter(pk__in=[ci.pk for ci in locked_cart]).delete()

        except ValueError as exc:
            messages.error(request, str(exc))
            return redirect('cart')

        if payment_method == 'demo_online':
            request.session['last_order_number'] = order.order_number
            return redirect('demo_payment', order_number=order.order_number)

        create_and_send_notification(
            user=user,
            order=order,
            title=f'Order Placed: {order.order_number}',
            message=(
                f'Hi {user.name}, your Cash on Delivery order {order.order_number} '
                f'for ₹{order.grand_total} has been placed successfully.\n'
                f'Payment status: Pending (pay upon delivery).'
            ),
        )
        request.session['last_order_number'] = order.order_number
        return redirect('thankyou')

    return render(
        request,
        'checkout.html',
        {
            'cart_items': cart_items,
            'addresses': addresses,
            'subtotal': subtotal,
            'shipping_charge': shipping_charge,
            'grand_total': grand_total,
            'free_shipping_threshold': FREE_SHIPPING_THRESHOLD,
        },
    )


@customer_required
@never_cache
def demo_payment(request, order_number):
    user = request.furni_user
    order = get_object_or_404(
        Order.objects.select_related('payment_record').prefetch_related('items'),
        order_number=order_number,
        user=user,
        payment_method='demo_online',
    )
    payment = getattr(order, 'payment_record', None)

    if order.payment_status == 'paid':
        messages.info(request, f'Order {order.order_number} is already paid (Demo).')
        request.session['last_order_number'] = order.order_number
        return redirect('thankyou')

    if order.status == 'cancelled':
        messages.warning(request, 'This order has been cancelled and cannot be paid.')
        return redirect('order_detail', pk=order.pk)

    if request.method == 'POST':
        outcome = (request.POST.get('outcome') or '').strip().lower()
        if outcome not in ('success', 'failure'):
            messages.error(request, 'Invalid demo payment action.')
            return redirect('demo_payment', order_number=order.order_number)

        try:
            with transaction.atomic():
                locked_order = Order.objects.select_for_update().get(pk=order.pk, user=user)
                locked_payment, _ = Payment.objects.select_for_update().get_or_create(
                    order=locked_order,
                    defaults={
                        'method': 'demo_online',
                        'amount': locked_order.grand_total,
                        'status': 'pending',
                        'is_demo': True,
                    },
                )

                # Idempotency guard against duplicate payment submissions
                if locked_order.payment_status == 'paid' or locked_payment.status == 'paid':
                    messages.info(request, 'This demo payment was already processed.')
                    request.session['last_order_number'] = locked_order.order_number
                    return redirect('thankyou')

                if locked_order.status == 'cancelled':
                    messages.warning(request, 'Cannot process payment for a cancelled order.')
                    return redirect('order_detail', pk=locked_order.pk)

                if outcome == 'success':
                    if not locked_order.stock_reduced:
                        items = list(locked_order.items.select_related('product'))
                        prod_ids = [it.product_id for it in items if it.product_id]
                        locked_prods = {
                            p.pk: p
                            for p in Product.objects.select_for_update().filter(pk__in=prod_ids)
                        }
                        for it in items:
                            prod = locked_prods.get(it.product_id)
                            if not prod or not prod.is_active:
                                raise ValueError(f'"{it.product_name}" is no longer available.')
                            if it.qty > prod.stock:
                                raise ValueError(
                                    f'Insufficient stock for "{it.product_name}". Only {prod.stock} left.'
                                )
                        for it in items:
                            prod = locked_prods[it.product_id]
                            prod.stock -= it.qty
                            prod.save(update_fields=['stock'])
                        locked_order.stock_reduced = True

                    locked_order.status = 'confirmed'
                    locked_order.payment_status = 'paid'
                    locked_order.save(update_fields=['status', 'payment_status', 'stock_reduced', 'updated_at'])
                    locked_order.items.update(item_status='confirmed')

                    locked_payment.transaction_ref = f'DEMO-OK-{uuid.uuid4().hex[:10].upper()}'
                    locked_payment.status = 'paid'
                    locked_payment.is_demo = True
                    locked_payment.notes = 'DEMO ONLY: Simulated payment succeeded. No real transaction occurred.'
                    locked_payment.save()

                    notif_title = f'Order Confirmed (Demo Payment): {locked_order.order_number}'
                    notif_msg = (
                        f'Hi {user.name}, your simulated demo payment for order {locked_order.order_number} '
                        f'(Ref: {locked_payment.transaction_ref}) succeeded.\n'
                        f'Amount: ₹{locked_order.grand_total} (DEMO - no real money charged).'
                    )
                else:
                    locked_order.payment_status = 'failed'
                    locked_order.save(update_fields=['payment_status', 'updated_at'])

                    locked_payment.transaction_ref = f'DEMO-FAIL-{uuid.uuid4().hex[:10].upper()}'
                    locked_payment.status = 'failed'
                    locked_payment.is_demo = True
                    locked_payment.notes = 'DEMO ONLY: Simulated payment failure. No money was charged.'
                    locked_payment.save()

                    notif_title = f'Demo Payment Failed: {locked_order.order_number}'
                    notif_msg = (
                        f'Hi {user.name}, the simulated demo payment for order {locked_order.order_number} '
                        f'was marked as Failed (Ref: {locked_payment.transaction_ref}). '
                        f'You can retry the demo payment or cancel the order from your Order History.'
                    )

        except ValueError as exc:
            messages.error(request, str(exc))
            return redirect('order_detail', pk=order.pk)

        create_and_send_notification(user=user, order=order, title=notif_title, message=notif_msg)

        if outcome == 'success':
            request.session['last_order_number'] = order.order_number
            messages.success(request, 'Demo payment succeeded! Your order is confirmed.')
            return redirect('thankyou')

        messages.error(
            request,
            'Demo payment simulated as FAILED. No real money was charged. You may retry or cancel the order.',
        )
        return redirect('order_detail', pk=order.pk)

    return render(
        request,
        'demo_payment.html',
        {'order': order, 'payment': payment},
    )


@customer_required
def thankyou(request):
    user = request.furni_user
    order_number = request.GET.get('order') or request.session.get('last_order_number')
    order = None
    if order_number:
        order = (
            Order.objects.filter(order_number=order_number, user=user)
            .select_related('payment_record')
            .prefetch_related('items')
            .first()
        )
    return render(request, 'thankyou.html', {'order': order})


# ---------------------------------------------------------------------------
# CUSTOMER ORDER MANAGEMENT
# ---------------------------------------------------------------------------

@customer_required
def order_history(request):
    user = request.furni_user
    orders = (
        Order.objects.filter(user=user)
        .select_related('payment_record')
        .prefetch_related('items')
    )
    return render(request, 'orders.html', {'orders': orders})


@customer_required
@never_cache
def order_detail(request, pk):
    user = request.furni_user
    order = get_object_or_404(
        Order.objects.select_related('payment_record').prefetch_related('items__product', 'items__seller'),
        pk=pk,
        user=user,
    )
    timeline = [
        ('pending', 'Order Placed'),
        ('confirmed', 'Confirmed'),
        ('processing', 'Processing'),
        ('shipped', 'Shipped'),
        ('out_for_delivery', 'Out for Delivery'),
        ('delivered', 'Delivered'),
    ]
    status_order = [t[0] for t in timeline]
    current_step = status_order.index(order.status) if order.status in status_order else -1

    return render(
        request,
        'order_detail.html',
        {
            'order': order,
            'timeline': timeline,
            'current_step': current_step,
        },
    )


@customer_required
@require_POST
def cancel_order(request, pk):
    user = request.furni_user
    with transaction.atomic():
        order = get_object_or_404(Order.objects.select_for_update(), pk=pk, user=user)
        if not order.can_cancel():
            messages.error(request, 'This order can no longer be cancelled.')
            return redirect('order_detail', pk=order.pk)

        if order.stock_reduced:
            items = list(order.items.select_related('product'))
            prod_ids = [it.product_id for it in items if it.product_id]
            locked_prods = {
                p.pk: p for p in Product.objects.select_for_update().filter(pk__in=prod_ids)
            }
            for it in items:
                if it.item_status != 'cancelled' and it.product_id in locked_prods:
                    prod = locked_prods[it.product_id]
                    prod.stock += it.qty
                    prod.save(update_fields=['stock'])
            order.stock_reduced = False

        order.status = 'cancelled'
        if order.payment_status == 'paid':
            order.payment_status = 'refunded'
            Payment.objects.filter(order=order).update(status='refunded')
        order.save(update_fields=['status', 'payment_status', 'stock_reduced', 'updated_at'])
        order.items.update(item_status='cancelled')

    create_and_send_notification(
        user=user,
        order=order,
        title=f'Order Cancelled: {order.order_number}',
        message=(
            f'Hi {user.name}, your order {order.order_number} has been cancelled. '
            f'Any reserved inventory has been restored.'
        ),
    )
    messages.info(request, f'Order {order.order_number} has been cancelled.')
    return redirect('order_detail', pk=order.pk)


@login_required_custom
def notifications(request):
    user = request.furni_user
    items = list(Notification.objects.filter(user=user).select_related('order')[:50])
    Notification.objects.filter(user=user, is_read=False).update(is_read=True)
    base_template = 'sheader.html' if user.is_seller else 'header.html'
    return render(
        request,
        'notifications.html',
        {'notifications': items, 'base_template': base_template},
    )


# ---------------------------------------------------------------------------
# SELLER MODULE (STRICT OWNERSHIP & ROLE ENFORCEMENT)
# ---------------------------------------------------------------------------

@seller_required
def sindex(request):
    user = request.furni_user
    seller_products = Product.objects.filter(user=user)
    seller_items = OrderItem.objects.filter(seller=user).select_related('order', 'order__user')

    total_products = seller_products.count()
    active_products = seller_products.filter(is_active=True).count()
    out_of_stock_products = seller_products.filter(stock=0).count()

    distinct_order_ids = seller_items.values_list('order_id', flat=True).distinct()
    total_orders = Order.objects.filter(pk__in=distinct_order_ids).count()
    pending_orders = (
        seller_items.filter(item_status='pending').values_list('order_id', flat=True).distinct().count()
    )

    gross_sales = (
        seller_items.exclude(item_status='cancelled').aggregate(total=Sum('line_total'))['total'] or 0
    )
    delivered_sales = (
        seller_items.filter(item_status='delivered').aggregate(total=Sum('line_total'))['total'] or 0
    )

    recent_items = seller_items.order_by('-order__created_at', '-id')[:8]
    low_stock_products = seller_products.filter(stock__lte=3).order_by('stock')[:5]

    return render(
        request,
        'sindex.html',
        {
            'seller': user,
            'total_products': total_products,
            'active_products': active_products,
            'out_of_stock_products': out_of_stock_products,
            'total_orders': total_orders,
            'pending_orders': pending_orders,
            'gross_sales': gross_sales,
            'delivered_sales': delivered_sales,
            'recent_items': recent_items,
            'low_stock_products': low_stock_products,
        },
    )


@seller_required
@never_cache
def add(request):
    user = request.furni_user
    categories = Product.category

    if not user.is_seller_approved:
        messages.error(request, 'Your seller account is awaiting approval or suspended.')
        return redirect('sindex')

    if request.method == 'POST':
        pname = (request.POST.get('pname') or '').strip()
        pcategory = (request.POST.get('pcategory') or '').strip().lower()
        pdesc = (request.POST.get('pdesc') or '').strip()
        material = (request.POST.get('material') or '').strip()
        dimensions = (request.POST.get('dimensions') or '').strip()
        is_active = request.POST.get('is_active', 'on') == 'on'
        pimage = request.FILES.get('pimage')

        pprice, price_err = _parse_positive_int(request.POST.get('pprice'), 'Price', min_val=1)
        stock, stock_err = _parse_positive_int(
            request.POST.get('stock', 10), 'Stock quantity', min_val=0, max_val=100_000
        )

        valid_cats = {c[0] for c in categories}
        error = None
        if not pname or len(pname) < 2:
            error = 'Product name must be at least 2 characters.'
        elif pcategory not in valid_cats:
            error = 'Please select a valid furniture category.'
        elif price_err:
            error = price_err
        elif stock_err:
            error = stock_err
        elif not pdesc or len(pdesc) < 10:
            error = 'Please enter a helpful description (at least 10 characters).'
        elif not pimage:
            error = 'Please upload a product image.'
        else:
            img_ok, img_err = validate_image_file(pimage)
            if not img_ok:
                error = img_err

        if error:
            return render(
                request,
                'add.html',
                {'msg': error, 'categories': categories, 'form_data': request.POST},
            )

        Product.objects.create(
            user=user,
            pname=pname,
            pcategory=pcategory,
            pprice=pprice,
            stock=stock,
            pdesc=pdesc,
            material=material,
            dimensions=dimensions,
            is_active=is_active,
            pimage=pimage,
        )
        messages.success(request, f'"{pname}" added to your store!')
        return redirect('view')

    return render(request, 'add.html', {'categories': categories})


@seller_required
@never_cache
def view(request):
    user = request.furni_user
    products = Product.objects.filter(user=user).order_by('-created_at', '-id')
    status_filter = (request.GET.get('status') or '').strip()
    if status_filter == 'active':
        products = products.filter(is_active=True)
    elif status_filter == 'inactive':
        products = products.filter(is_active=False)
    elif status_filter == 'out_of_stock':
        products = products.filter(stock=0)
    return render(request, 'view.html', {'product': products, 'status_filter': status_filter})


@seller_required
@never_cache
def edit(request, pk):
    user = request.furni_user
    # Strict backend ownership check: another seller or customer gets 404
    product = get_object_or_404(Product, pk=pk, user=user)
    categories = Product.category

    if request.method == 'POST':
        pname = (request.POST.get('pname') or '').strip()
        pcategory = (request.POST.get('pcategory') or '').strip().lower()
        pdesc = (request.POST.get('pdesc') or '').strip()
        material = (request.POST.get('material') or '').strip()
        dimensions = (request.POST.get('dimensions') or '').strip()
        is_active = request.POST.get('is_active') == 'on'
        pimage = request.FILES.get('pimage')

        pprice, price_err = _parse_positive_int(request.POST.get('pprice'), 'Price', min_val=1)
        stock, stock_err = _parse_positive_int(
            request.POST.get('stock', 0), 'Stock quantity', min_val=0, max_val=100_000
        )

        valid_cats = {c[0] for c in categories}
        error = None
        if not pname or len(pname) < 2:
            error = 'Product name must be at least 2 characters.'
        elif pcategory not in valid_cats:
            error = 'Please select a valid furniture category.'
        elif price_err:
            error = price_err
        elif stock_err:
            error = stock_err
        elif not pdesc or len(pdesc) < 10:
            error = 'Please enter a description (at least 10 characters).'
        elif pimage:
            img_ok, img_err = validate_image_file(pimage)
            if not img_ok:
                error = img_err

        if error:
            return render(
                request,
                'edit.html',
                {'product': product, 'categories': categories, 'msg': error},
            )

        product.pname = pname
        product.pcategory = pcategory
        product.pprice = pprice
        product.stock = stock
        product.pdesc = pdesc
        product.material = material
        product.dimensions = dimensions
        product.is_active = is_active
        if pimage:
            product.pimage = pimage
        product.save()

        messages.success(request, f'"{product.pname}" updated successfully.')
        return redirect('view')

    return render(request, 'edit.html', {'product': product, 'categories': categories})


@seller_required
@require_POST
def delete(request, pk):
    user = request.furni_user
    # Strict backend ownership check + POST-only protection
    product = get_object_or_404(Product, pk=pk, user=user)
    name = product.pname
    product.delete()
    messages.info(request, f'"{name}" has been deleted.')
    return redirect('view')


@seller_required
@require_POST
def seller_toggle_product(request, pk):
    user = request.furni_user
    product = get_object_or_404(Product, pk=pk, user=user)
    product.is_active = not product.is_active
    product.save(update_fields=['is_active'])
    state_label = 'Active' if product.is_active else 'Inactive'
    messages.success(request, f'"{product.pname}" is now {state_label}.')
    return redirect('view')


@seller_required
def seller_orders(request):
    user = request.furni_user
    status_filter = (request.GET.get('status') or '').strip()

    order_items = (
        OrderItem.objects.filter(seller=user)
        .select_related('order', 'order__user', 'product')
        .order_by('-order__created_at', '-id')
    )
    if status_filter in {c[0] for c in Order.STATUS_CHOICES}:
        order_items = order_items.filter(item_status=status_filter)

    return render(
        request,
        'seller_orders.html',
        {
            'order_items': order_items,
            'status_choices': Order.STATUS_CHOICES,
            'status_filter': status_filter,
        },
    )


@seller_required
@never_cache
def seller_order_detail(request, pk):
    user = request.furni_user
    # Strictly ensure this order contains at least one item owned by this seller
    order = get_object_or_404(
        Order.objects.filter(items__seller=user).distinct(),
        pk=pk,
    )
    seller_items = list(
        OrderItem.objects.filter(order=order, seller=user).select_related('product')
    )
    seller_subtotal = sum(item.line_total for item in seller_items)

    # Compute valid next transitions per item
    status_labels = dict(Order.STATUS_CHOICES)
    for item in seller_items:
        item.next_status_choices = [
            (s, status_labels.get(s, s.title()))
            for s in Order.VALID_TRANSITIONS.get(item.item_status, [])
        ]

    return render(
        request,
        'seller_order_detail.html',
        {
            'order': order,
            'seller_items': seller_items,
            'seller_subtotal': seller_subtotal,
        },
    )


@seller_required
@require_POST
def seller_update_order_status(request, pk):
    user = request.furni_user
    new_status = (request.POST.get('item_status') or '').strip()
    mark_cod_paid = request.POST.get('mark_cod_paid') == 'on'

    if new_status not in dict(Order.STATUS_CHOICES):
        messages.error(request, 'Invalid order status.')
        return redirect('seller_orders')

    with transaction.atomic():
        # Strictly verify ownership of this OrderItem
        item = get_object_or_404(
            OrderItem.objects.select_for_update().select_related('order', 'product'),
            pk=pk,
            seller=user,
        )
        order = Order.objects.select_for_update().get(pk=item.order_id)

        if not item.can_transition_to(new_status):
            messages.error(
                request,
                f'Invalid status transition from {item.get_item_status_display()} to {dict(Order.STATUS_CHOICES).get(new_status)}.',
            )
            return redirect('seller_order_detail', pk=order.pk)

        if new_status == 'cancelled' and order.stock_reduced and item.product_id:
            prod = Product.objects.select_for_update().filter(pk=item.product_id).first()
            if prod:
                prod.stock += item.qty
                prod.save(update_fields=['stock'])

        item.item_status = new_status
        item.save(update_fields=['item_status'])

        _sync_order_status_from_items(order)

        # If all items in order were cancelled, update stock_reduced flag
        if order.status == 'cancelled':
            order.stock_reduced = False
            if order.payment_status == 'paid':
                order.payment_status = 'refunded'
                Payment.objects.filter(order=order).update(status='refunded')
            order.save(update_fields=['stock_reduced', 'payment_status', 'updated_at'])

        # Allow marking COD payment as Paid when delivered
        if (
            order.status == 'delivered'
            and order.payment_method == 'cod'
            and order.payment_status == 'pending'
            and mark_cod_paid
        ):
            order.payment_status = 'paid'
            order.save(update_fields=['payment_status', 'updated_at'])
            Payment.objects.filter(order=order).update(
                status='paid',
                notes='COD payment collected upon delivery.',
            )

    create_and_send_notification(
        user=order.user,
        order=order,
        title=f'Order Update ({order.order_number}): {order.get_status_display()}',
        message=(
            f'Hi {order.user.name}, item "{item.product_name}" in your order '
            f'{order.order_number} is now marked as "{item.get_item_status_display()}".'
        ),
    )
    messages.success(request, f'Updated "{item.product_name}" to {item.get_item_status_display()}.')
    return redirect('seller_order_detail', pk=order.pk)
