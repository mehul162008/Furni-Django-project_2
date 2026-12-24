from .models import Notification, Wishlist, cart
from .utils import get_logged_in_user


def furni_context(request):
    """Provide safe global user, cart, wishlist, and notification counts to templates."""
    user = get_logged_in_user(request)
    if not user:
        return {
            'current_user': None,
            'cart_count': 0,
            'wishlist_count': 0,
            'unread_notifications_count': 0,
        }

    cart_count = cart.objects.filter(user=user, payment=False).count()
    wishlist_count = Wishlist.objects.filter(user=user).count()
    unread_count = Notification.objects.filter(user=user, is_read=False).count()

    return {
        'current_user': user,
        'cart_count': cart_count,
        'wishlist_count': wishlist_count,
        'unread_notifications_count': unread_count,
    }
