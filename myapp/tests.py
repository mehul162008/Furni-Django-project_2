from io import BytesIO
from PIL import Image

from django.contrib.auth.models import User as AuthUser
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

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


def make_test_image(name='test.png', color=(60, 120, 80)):
    buf = BytesIO()
    img = Image.new('RGB', (100, 100), color)
    img.save(buf, format='PNG')
    buf.seek(0)
    return SimpleUploadedFile(name, buf.read(), content_type='image/png')


class FurniMarketplaceTestCase(TestCase):
    def setUp(self):
        self.client = Client()

        self.customer = USER(
            name='Aarav Customer',
            email='aarav@example.com',
            mobile=9000000001,
            usertype='customer',
        )
        self.customer.set_password('secret123')
        self.customer.save()

        self.other_customer = USER(
            name='Priya Buyer',
            email='priya@example.com',
            mobile=9000000002,
            usertype='customer',
        )
        self.other_customer.set_password('secret123')
        self.other_customer.save()

        self.seller1 = USER(
            name='Studio One',
            email='seller1@example.com',
            mobile=9111111111,
            usertype='seller',
            business_name='Studio One Furniture',
            seller_status='approved',
        )
        self.seller1.set_password('seller123')
        self.seller1.save()

        self.seller2 = USER(
            name='Studio Two',
            email='seller2@example.com',
            mobile=9222222222,
            usertype='seller',
            business_name='Studio Two Craft',
            seller_status='approved',
        )
        self.seller2.set_password('seller123')
        self.seller2.save()

        self.sofa = Product.objects.create(
            user=self.seller1,
            pcategory='sofa',
            pname='Nordic Linen Sofa',
            pprice=6000,
            pdesc='Comfortable three-seater linen sofa for modern living rooms.',
            stock=5,
            is_active=True,
        )
        self.chair = Product.objects.create(
            user=self.seller2,
            pcategory='chair',
            pname='Oak Lounge Chair',
            pprice=2500,
            pdesc='Minimalist solid oak lounge chair crafted for daily comfort.',
            stock=3,
            is_active=True,
        )
        self.out_of_stock_table = Product.objects.create(
            user=self.seller1,
            pcategory='table',
            pname='Walnut Coffee Table',
            pprice=3500,
            pdesc='Low walnut coffee table with matte finish.',
            stock=0,
            is_active=True,
        )

    def _login(self, email, password):
        return self.client.post(
            reverse('login'), {'email': email, 'password': password}, follow=False
        )

    # ------------------------------------------------------------------
    # Public pages & discovery
    # ------------------------------------------------------------------
    def test_public_pages_render(self):
        for name in ('home', 'index', 'shop', 'about', 'services', 'blog', 'login', 'signup'):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 200, f'Page {name} failed')

    def test_shop_search_filter_and_sort(self):
        resp = self.client.get(reverse('shop'), {'q': 'Nordic'})
        self.assertContains(resp, 'Nordic Linen Sofa')
        self.assertNotContains(resp, 'Oak Lounge Chair')

        resp = self.client.get(reverse('shop'), {'category': 'chair'})
        self.assertContains(resp, 'Oak Lounge Chair')
        self.assertNotContains(resp, 'Nordic Linen Sofa')

        resp = self.client.get(reverse('shop'), {'in_stock': '1'})
        self.assertNotContains(resp, 'Walnut Coffee Table')

        resp = self.client.get(reverse('shop'), {'min_price': '5000'})
        self.assertContains(resp, 'Nordic Linen Sofa')
        self.assertNotContains(resp, 'Oak Lounge Chair')

        resp = self.client.get(reverse('shop'), {'sort': 'price_asc'})
        self.assertEqual(resp.status_code, 200)
        products = list(resp.context['product'])
        self.assertEqual(products[0].pk, self.chair.pk)

    # ------------------------------------------------------------------
    # Authentication & password security
    # ------------------------------------------------------------------
    def test_signup_hashes_password_and_prevents_duplicates(self):
        resp = self.client.post(
            reverse('signup'),
            {
                'usertype': 'customer',
                'name': 'Rohan Verma',
                'email': 'rohan@example.com',
                'mobile': '9888777666',
                'password': 'strongpassword',
                'cpassword': 'strongpassword',
            },
        )
        self.assertRedirects(resp, reverse('login'))
        u = USER.objects.get(email='rohan@example.com')
        self.assertNotEqual(u.password, 'strongpassword')
        self.assertTrue(u.check_password('strongpassword'))

        # Duplicate email rejected
        resp_dup = self.client.post(
            reverse('signup'),
            {
                'usertype': 'customer',
                'name': 'Rohan Duplicate',
                'email': 'rohan@example.com',
                'mobile': '9888777665',
                'password': 'strongpassword',
                'cpassword': 'strongpassword',
            },
        )
        self.assertEqual(resp_dup.status_code, 200)
        self.assertContains(resp_dup, 'already exists')

    def test_newpass_cannot_bypass_otp_verification(self):
        # Attempt to set password directly without verifying OTP
        session = self.client.session
        session['reset_email'] = self.customer.email
        session['reset_otp_verified'] = False
        session.save()

        resp = self.client.post(
            reverse('newpass'),
            {'npassword': 'hackedpassword', 'cnpassword': 'hackedpassword'},
        )
        self.assertRedirects(resp, reverse('fpass'))
        self.customer.refresh_from_db()
        self.assertTrue(self.customer.check_password('secret123'))
        self.assertFalse(self.customer.check_password('hackedpassword'))

    def test_login_logout_flow(self):
        resp = self._login('aarav@example.com', 'wrongpass')
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Invalid email or password')

        resp = self._login('aarav@example.com', 'secret123')
        self.assertRedirects(resp, reverse('index'))

        resp = self.client.get(reverse('logout'))
        self.assertRedirects(resp, reverse('login'))

    # ------------------------------------------------------------------
    # Wishlist & Cart
    # ------------------------------------------------------------------
    def test_wishlist_prevents_duplicates_and_moves_to_cart(self):
        self._login('aarav@example.com', 'secret123')
        self.client.post(reverse('addwhis', kwargs={'pk': self.sofa.pk}))
        self.client.post(reverse('addwhis', kwargs={'pk': self.sofa.pk}))
        self.assertEqual(Wishlist.objects.filter(user=self.customer, product=self.sofa).count(), 1)

        wish = Wishlist.objects.get(user=self.customer, product=self.sofa)
        resp = self.client.post(reverse('move_to_cart', kwargs={'pk': wish.pk}))
        self.assertRedirects(resp, reverse('cart'))
        self.assertFalse(Wishlist.objects.filter(pk=wish.pk).exists())
        self.assertTrue(CartModel.objects.filter(user=self.customer, product=self.sofa, payment=False).exists())

    def test_cart_validates_stock_and_blocks_out_of_stock(self):
        self._login('aarav@example.com', 'secret123')
        self.client.post(reverse('shopaddcart', kwargs={'pk': self.out_of_stock_table.pk}), {'qty': 1})
        self.assertFalse(CartModel.objects.filter(user=self.customer, product=self.out_of_stock_table).exists())

        # Chair has stock=3; requesting qty=5 should cap at 3
        self.client.post(reverse('shopaddcart', kwargs={'pk': self.chair.pk}), {'qty': 5})
        item = CartModel.objects.get(user=self.customer, product=self.chair, payment=False)
        self.assertEqual(item.qty, 3)

        # Updating qty to 10 caps back to 3
        self.client.post(reverse('update_cart', kwargs={'pk': item.pk}), {'qty': 10})
        item.refresh_from_db()
        self.assertEqual(item.qty, 3)

        # Invalid negative quantity rejected
        self.client.post(reverse('update_cart', kwargs={'pk': item.pk}), {'qty': -2})
        item.refresh_from_db()
        self.assertEqual(item.qty, 3)

    # ------------------------------------------------------------------
    # Checkout, COD, Demo Payment & Stock Management
    # ------------------------------------------------------------------
    def test_cod_checkout_and_cancel_restores_stock(self):
        self._login('aarav@example.com', 'secret123')
        self.client.post(reverse('shopaddcart', kwargs={'pk': self.sofa.pk}), {'qty': 1})

        resp = self.client.post(
            reverse('checkout'),
            {
                'delivery_name': 'Aarav',
                'delivery_phone': '9000000001',
                'delivery_address': '12 MG Road',
                'city': 'Pune',
                'state': 'Maharashtra',
                'postal_code': '411001',
                'country': 'India',
                'payment_method': 'cod',
                'save_address': 'on',
            },
        )
        self.assertRedirects(resp, reverse('thankyou'))

        order = Order.objects.get(user=self.customer)
        self.assertEqual(order.subtotal, 6000)
        self.assertEqual(order.shipping_charge, 0)  # Free shipping >= 5000
        self.assertEqual(order.grand_total, 6000)
        self.assertEqual(order.payment_method, 'cod')
        self.assertEqual(order.payment_status, 'pending')
        self.assertEqual(order.status, 'pending')
        self.assertTrue(order.stock_reduced)
        self.assertTrue(Address.objects.filter(user=self.customer).exists())
        self.assertTrue(Notification.objects.filter(user=self.customer, order=order).exists())

        self.sofa.refresh_from_db()
        self.assertEqual(self.sofa.stock, 4)

        # Cancel restores stock
        resp = self.client.post(reverse('cancel_order', kwargs={'pk': order.pk}))
        self.assertRedirects(resp, reverse('order_detail', kwargs={'pk': order.pk}))
        order.refresh_from_db()
        self.sofa.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertEqual(self.sofa.stock, 5)

    def test_demo_payment_failure_and_retry_success_and_idempotency(self):
        self._login('aarav@example.com', 'secret123')
        self.client.post(reverse('shopaddcart', kwargs={'pk': self.chair.pk}), {'qty': 1})

        resp = self.client.post(
            reverse('checkout'),
            {
                'delivery_name': 'Aarav',
                'delivery_phone': '9000000001',
                'delivery_address': '42 Park Lane',
                'city': 'Mumbai',
                'state': 'Maharashtra',
                'postal_code': '400001',
                'payment_method': 'demo_online',
            },
        )
        order = Order.objects.get(user=self.customer)
        self.assertRedirects(resp, reverse('demo_payment', kwargs={'order_number': order.order_number}))
        self.assertEqual(order.shipping_charge, 199)  # Below 5000
        self.assertEqual(order.grand_total, 2699)
        self.assertFalse(order.stock_reduced)

        # Simulate FAILED demo payment -> stock MUST remain unchanged
        self.client.post(
            reverse('demo_payment', kwargs={'order_number': order.order_number}),
            {'outcome': 'failure'},
        )
        order.refresh_from_db()
        self.chair.refresh_from_db()
        self.assertEqual(order.payment_status, 'failed')
        self.assertEqual(self.chair.stock, 3)

        # Retry with SUCCESS -> stock decrements once, order confirmed, payment paid
        resp = self.client.post(
            reverse('demo_payment', kwargs={'order_number': order.order_number}),
            {'outcome': 'success'},
        )
        self.assertRedirects(resp, reverse('thankyou'))
        order.refresh_from_db()
        self.chair.refresh_from_db()
        payment = Payment.objects.get(order=order)
        self.assertEqual(order.status, 'confirmed')
        self.assertEqual(order.payment_status, 'paid')
        self.assertTrue(payment.is_demo)
        self.assertTrue(payment.transaction_ref.startswith('DEMO-OK-'))
        self.assertEqual(self.chair.stock, 2)

        # Duplicate POST must NOT double-decrement stock
        self.client.post(
            reverse('demo_payment', kwargs={'order_number': order.order_number}),
            {'outcome': 'success'},
        )
        self.chair.refresh_from_db()
        self.assertEqual(self.chair.stock, 2)

    # ------------------------------------------------------------------
    # Verified Reviews
    # ------------------------------------------------------------------
    def test_review_requires_verified_purchase_and_prevents_duplicates(self):
        # Unpurchased user cannot review
        self._login('priya@example.com', 'secret123')
        self.client.post(
            reverse('add_review', kwargs={'pk': self.sofa.pk}),
            {'rating': 5, 'comment': 'Fake review without buying'},
        )
        self.assertEqual(Review.objects.filter(product=self.sofa).count(), 0)

        # Customer buys and demo-pays for sofa
        self.client.get(reverse('logout'))
        self._login('aarav@example.com', 'secret123')
        self.client.post(reverse('shopaddcart', kwargs={'pk': self.sofa.pk}), {'qty': 1})
        self.client.post(
            reverse('checkout'),
            {
                'delivery_name': 'Aarav',
                'delivery_phone': '9000000001',
                'delivery_address': '99 Hill Rd',
                'city': 'Surat',
                'state': 'Gujarat',
                'postal_code': '395001',
                'payment_method': 'demo_online',
            },
        )
        order = Order.objects.get(user=self.customer)
        self.client.post(
            reverse('demo_payment', kwargs={'order_number': order.order_number}),
            {'outcome': 'success'},
        )

        # Submit verified review
        self.client.post(
            reverse('add_review', kwargs={'pk': self.sofa.pk}),
            {'rating': 5, 'comment': 'Really comfortable linen sofa!'},
        )
        self.assertEqual(Review.objects.filter(product=self.sofa, user=self.customer).count(), 1)
        self.assertEqual(self.sofa.average_rating, 5.0)

        # Duplicate review blocked
        self.client.post(
            reverse('add_review', kwargs={'pk': self.sofa.pk}),
            {'rating': 3, 'comment': 'Second duplicate review'},
        )
        self.assertEqual(Review.objects.filter(product=self.sofa, user=self.customer).count(), 1)

    # ------------------------------------------------------------------
    # Seller Security & Ownership Isolation
    # ------------------------------------------------------------------
    def test_customer_cannot_access_seller_pages(self):
        self._login('aarav@example.com', 'secret123')
        for url in (
            reverse('sindex'),
            reverse('add'),
            reverse('view'),
            reverse('seller_orders'),
        ):
            resp = self.client.get(url)
            self.assertRedirects(resp, reverse('index'))

    def test_seller_cannot_modify_or_delete_other_seller_product(self):
        self._login('seller2@example.com', 'seller123')

        # seller2 tries to edit seller1's sofa -> 404
        resp = self.client.get(reverse('edit', kwargs={'pk': self.sofa.pk}))
        self.assertEqual(resp.status_code, 404)

        resp = self.client.post(
            reverse('edit', kwargs={'pk': self.sofa.pk}),
            {
                'pname': 'Hacked Sofa',
                'pcategory': 'sofa',
                'pprice': 1,
                'stock': 1,
                'pdesc': 'Should never overwrite another seller product',
            },
        )
        self.assertEqual(resp.status_code, 404)
        self.sofa.refresh_from_db()
        self.assertEqual(self.sofa.pname, 'Nordic Linen Sofa')

        # seller2 tries to delete seller1's sofa -> 404
        resp = self.client.post(reverse('delete', kwargs={'pk': self.sofa.pk}))
        self.assertEqual(resp.status_code, 404)
        self.assertTrue(Product.objects.filter(pk=self.sofa.pk).exists())

        # seller2 tries to toggle seller1's sofa -> 404
        resp = self.client.post(reverse('seller_toggle_product', kwargs={'pk': self.sofa.pk}))
        self.assertEqual(resp.status_code, 404)

    def test_seller_cannot_create_product_with_negative_price_or_bad_upload(self):
        self._login('seller1@example.com', 'seller123')
        resp = self.client.post(
            reverse('add'),
            {
                'pname': 'Bad Price Desk',
                'pcategory': 'desk',
                'pprice': -500,
                'stock': 5,
                'pdesc': 'Desk with an invalid negative price value.',
                'pimage': make_test_image(),
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'at least 1')
        self.assertFalse(Product.objects.filter(pname='Bad Price Desk').exists())

        # Valid product creation succeeds
        resp = self.client.post(
            reverse('add'),
            {
                'pname': 'Teak Writing Desk',
                'pcategory': 'desk',
                'pprice': 8500,
                'stock': 4,
                'pdesc': 'Solid teak minimalist writing desk with drawer.',
                'material': 'Teak Wood',
                'is_active': 'on',
                'pimage': make_test_image('desk.png'),
            },
        )
        self.assertRedirects(resp, reverse('view'))
        self.assertTrue(Product.objects.filter(pname='Teak Writing Desk', user=self.seller1).exists())

    def test_seller_order_privacy_and_status_transitions(self):
        # Customer buys sofa (seller1) only
        self._login('aarav@example.com', 'secret123')
        self.client.post(reverse('shopaddcart', kwargs={'pk': self.sofa.pk}), {'qty': 1})
        self.client.post(
            reverse('checkout'),
            {
                'delivery_name': 'Aarav',
                'delivery_phone': '9000000001',
                'delivery_address': '10 Oak St',
                'city': 'Delhi',
                'state': 'Delhi',
                'postal_code': '110001',
                'payment_method': 'cod',
            },
        )
        order = Order.objects.get(user=self.customer)
        order_item = OrderItem.objects.get(order=order, seller=self.seller1)
        self.client.get(reverse('logout'))

        # seller2 CANNOT access seller1's order
        self._login('seller2@example.com', 'seller123')
        resp = self.client.get(reverse('seller_order_detail', kwargs={'pk': order.pk}))
        self.assertEqual(resp.status_code, 404)
        self.client.get(reverse('logout'))

        # seller1 CAN view and advance valid transitions; invalid jump blocked
        self._login('seller1@example.com', 'seller123')
        resp = self.client.get(reverse('seller_order_detail', kwargs={'pk': order.pk}))
        self.assertEqual(resp.status_code, 200)

        # Invalid jump: pending -> delivered directly
        self.client.post(
            reverse('seller_update_order_status', kwargs={'pk': order_item.pk}),
            {'item_status': 'delivered'},
        )
        order_item.refresh_from_db()
        self.assertEqual(order_item.item_status, 'pending')

        # Valid progression: pending -> confirmed -> shipped -> delivered (+ mark COD paid)
        for next_st, extra in [
            ('confirmed', {}),
            ('shipped', {}),
            ('delivered', {'mark_cod_paid': 'on'}),
        ]:
            self.client.post(
                reverse('seller_update_order_status', kwargs={'pk': order_item.pk}),
                {'item_status': next_st, **extra},
            )
            order_item.refresh_from_db()
            self.assertEqual(order_item.item_status, next_st)

        order.refresh_from_db()
        self.assertEqual(order.status, 'delivered')
        self.assertEqual(order.payment_status, 'paid')

        # Seller dashboard & notifications render
        self.assertEqual(self.client.get(reverse('sindex')).status_code, 200)
        self.assertEqual(self.client.get(reverse('notifications')).status_code, 200)

    def test_admin_panel_accessible_only_to_staff(self):
        # Unauthenticated redirects to admin login
        resp = self.client.get('/admin/')
        self.assertEqual(resp.status_code, 302)

        # Superuser can open admin and Furni changelists
        admin_user = AuthUser.objects.create_superuser('admin', 'admin@example.com', 'adminpass123')
        self.client.force_login(admin_user)
        for model_slug in ('user', 'product', 'order', 'payment', 'review'):
            resp = self.client.get(f'/admin/myapp/{model_slug}/')
            self.assertEqual(resp.status_code, 200, f'Admin {model_slug} failed')

    # ------------------------------------------------------------------
    # CSRF Protection & Cache-Control Verification
    # ------------------------------------------------------------------
    def _extract_csrf_token(self, response):
        import re
        match = re.search(
            r'name="csrfmiddlewaretoken" value="([^"]+)"',
            response.content.decode('utf-8'),
        )
        self.assertIsNotNone(match, 'CSRF token hidden input missing from form response')
        return match.group(1)

    def test_csrf_enforced_across_auth_wishlist_cart_and_checkout(self):
        c = Client(enforce_csrf_checks=True, HTTP_HOST='127.0.0.1:8000')

        # Missing CSRF token MUST return 403
        resp_missing = c.post(
            reverse('login'),
            {'email': 'aarav@example.com', 'password': 'secret123'},
        )
        self.assertEqual(resp_missing.status_code, 403)

        # GET /login/ sets CSRF cookie + no-store cache header
        r_login = c.get(reverse('login'))
        self.assertIn('no-store', r_login.headers.get('Cache-Control', ''))
        login_token = self._extract_csrf_token(r_login)

        # Untrusted origin MUST be rejected with 403
        resp_evil = c.post(
            reverse('login'),
            {
                'email': 'aarav@example.com',
                'password': 'secret123',
                'csrfmiddlewaretoken': login_token,
            },
            HTTP_ORIGIN='http://evil.example.com',
        )
        self.assertEqual(resp_evil.status_code, 403)

        # Trusted local dev origin + valid token succeeds
        resp_login = c.post(
            reverse('login'),
            {
                'email': 'aarav@example.com',
                'password': 'secret123',
                'csrfmiddlewaretoken': login_token,
            },
            HTTP_ORIGIN='http://localhost:8000',
        )
        self.assertRedirects(resp_login, reverse('index'))

        # Shop -> Wishlist & Cart with real rendered CSRF tokens
        r_shop = c.get(reverse('shop'))
        self.assertIn('no-store', r_shop.headers.get('Cache-Control', ''))
        shop_token = self._extract_csrf_token(r_shop)

        resp_wish = c.post(
            reverse('addwhis', kwargs={'pk': self.sofa.pk}),
            {'csrfmiddlewaretoken': shop_token},
        )
        self.assertRedirects(resp_wish, reverse('wishlist'))

        resp_cart = c.post(
            reverse('shopaddcart', kwargs={'pk': self.chair.pk}),
            {'qty': '1', 'csrfmiddlewaretoken': shop_token},
        )
        self.assertRedirects(resp_cart, reverse('cart'))

        # Cart & Checkout return no-store and accept valid tokens
        r_cart = c.get(reverse('cart'))
        self.assertIn('no-store', r_cart.headers.get('Cache-Control', ''))

        r_checkout = c.get(reverse('checkout'))
        self.assertIn('no-store', r_checkout.headers.get('Cache-Control', ''))
        checkout_token = self._extract_csrf_token(r_checkout)

        resp_order = c.post(
            reverse('checkout'),
            {
                'delivery_name': 'Aarav',
                'delivery_phone': '9000000001',
                'delivery_address': '10 CSRF Lane',
                'city': 'Pune',
                'state': 'Maharashtra',
                'postal_code': '411001',
                'payment_method': 'cod',
                'csrfmiddlewaretoken': checkout_token,
            },
        )
        self.assertRedirects(resp_order, reverse('thankyou'))

        # Invalid/stale CSRF token MUST still be rejected with 403
        resp_stale = c.post(
            reverse('addwhis', kwargs={'pk': self.chair.pk}),
            {'csrfmiddlewaretoken': 'stale-invalid-token'},
        )
        self.assertEqual(resp_stale.status_code, 403)
