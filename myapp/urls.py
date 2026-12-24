"""
URL configuration for myapp.
All existing route names are preserved for full backwards compatibility.
"""

from django.urls import path
from myapp import views

urlpatterns = [
    # Public pages
    path('', views.index, name='home'),
    path('index/', views.index, name='index'),
    path('about/', views.about, name='about'),
    path('blog/', views.blog, name='blog'),
    path('services/', views.services, name='services'),

    # Authentication & password reset
    path('signup/', views.signup, name='signup'),
    path('login/', views.login, name='login'),
    path('logout/', views.logout, name='logout'),
    path('fpass/', views.fpass, name='fpass'),
    path('otp/', views.otp, name='otp'),
    path('newpass/', views.newpass, name='newpass'),

    # Profile & addresses
    path('uprofile/', views.uprofile, name='uprofile'),
    path('profile/password/', views.change_password, name='change_password'),
    path('profile/addresses/', views.manage_addresses, name='manage_addresses'),
    path('profile/addresses/delete/<int:pk>/', views.delete_address, name='delete_address'),
    path('profile/addresses/default/<int:pk>/', views.set_default_address, name='set_default_address'),
    path('notifications/', views.notifications, name='notifications'),

    # Product discovery & reviews
    path('shop/', views.shop, name='shop'),
    path('product/<int:pk>/', views.product_detail, name='product_detail'),
    path('product/<int:pk>/review/', views.add_review, name='add_review'),

    # Wishlist
    path('wishlist/', views.wishlist, name='wishlist'),
    path('addwhis/<int:pk>/', views.addwhis, name='addwhis'),
    path('dwhis/<int:pk>/', views.dwhis, name='dwhis'),
    path('wishlist/move/<int:pk>/', views.move_to_cart, name='move_to_cart'),

    # Cart
    path('cart/', views.cart, name='cart'),
    path('shopaddcart/<int:pk>/', views.shopaddcart, name='shopaddcart'),
    path('cart/update/<int:pk>/', views.update_cart, name='update_cart'),
    path('dcart/<int:pk>/', views.dcart, name='dcart'),

    # Checkout, demo payment & orders
    path('checkout/', views.checkout, name='checkout'),
    path('payment/demo/<str:order_number>/', views.demo_payment, name='demo_payment'),
    path('thankyou/', views.thankyou, name='thankyou'),
    path('orders/', views.order_history, name='order_history'),
    path('orders/<int:pk>/', views.order_detail, name='order_detail'),
    path('orders/<int:pk>/cancel/', views.cancel_order, name='cancel_order'),

    # Seller module
    path('sindex/', views.sindex, name='sindex'),
    path('add/', views.add, name='add'),
    path('view/', views.view, name='view'),
    path('edit/<int:pk>/', views.edit, name='edit'),
    path('delete/<int:pk>/', views.delete, name='delete'),
    path('seller/product/<int:pk>/toggle/', views.seller_toggle_product, name='seller_toggle_product'),
    path('seller/orders/', views.seller_orders, name='seller_orders'),
    path('seller/orders/<int:pk>/', views.seller_order_detail, name='seller_order_detail'),
    path('seller/orders/<int:pk>/status/', views.seller_update_order_status, name='seller_update_order_status'),
]
