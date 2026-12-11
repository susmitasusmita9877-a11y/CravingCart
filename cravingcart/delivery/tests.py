from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import Cart, Customer, Item, Restaurant


class AddToCartTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            username='customer',
            password='password',
            email='customer@example.com',
            mobile='1234567890',
        )
        self.restaurant = Restaurant.objects.create(
            name='Test Restaurant',
            cuisine='Test',
            rating=4.5,
        )
        self.item = Item.objects.create(
            restaurant=self.restaurant,
            name='Test Item',
            description='Test menu item',
            price=12.35,
        )

    def test_adding_item_returns_to_menu_with_success_confirmation(self):
        response = self.client.post(
            reverse('add_to_cart', args=[self.item.id, self.customer.username]),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'delivery/customer_menu.html')
        self.assertContains(response, 'Test Item was added to your cart.')
        self.assertContains(response, 'View cart')
        self.assertQuerySetEqual(
            Cart.objects.get(customer=self.customer).items.all(),
            [self.item],
        )

    def test_adding_item_requires_post(self):
        response = self.client.get(
            reverse('add_to_cart', args=[self.item.id, self.customer.username]),
        )

        self.assertEqual(response.status_code, 405)
        self.assertFalse(Cart.objects.exists())


class RemoveFromCartTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            username='customer',
            password='password',
            email='customer@example.com',
            mobile='1234567890',
        )
        restaurant = Restaurant.objects.create(
            name='Test Restaurant',
            cuisine='Test',
            rating=4.5,
        )
        self.item = Item.objects.create(
            restaurant=restaurant,
            name='Test Item',
            description='Test menu item',
            price=12.35,
        )
        self.other_item = Item.objects.create(
            restaurant=restaurant,
            name='Another Item',
            description='Another test item',
            price=8.00,
        )
        self.cart = Cart.objects.create(customer=self.customer)
        self.cart.items.add(self.item, self.other_item)

    def test_removing_item_returns_to_cart_and_keeps_other_items(self):
        response = self.client.post(
            reverse('remove_from_cart', args=[self.item.id, self.customer.username]),
            follow=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, 'delivery/cart.html')
        self.assertContains(response, 'Test Item was removed from your cart.')
        self.assertNotContains(response, '<strong>Test Item</strong>')
        self.assertContains(response, 'Another Item')
        self.assertQuerySetEqual(self.cart.items.all(), [self.other_item])

    def test_removing_item_requires_post(self):
        response = self.client.get(
            reverse('remove_from_cart', args=[self.item.id, self.customer.username]),
        )

        self.assertEqual(response.status_code, 405)
        self.assertQuerySetEqual(
            self.cart.items.order_by('id'),
            [self.item, self.other_item],
        )


@override_settings(RAZORPAY_KEY_ID='test_key', RAZORPAY_KEY_SECRET='test_secret')
class CheckoutTests(TestCase):
    def setUp(self):
        self.customer = Customer.objects.create(
            username='customer',
            password='password',
            email='customer@example.com',
            mobile='1234567890',
        )
        restaurant = Restaurant.objects.create(
            name='Test Restaurant',
            cuisine='Test',
            rating=4.5,
        )
        self.item = Item.objects.create(
            restaurant=restaurant,
            name='Test Item',
            description='Test order item',
            price=12.35,
        )
        self.cart = Cart.objects.create(customer=self.customer)
        self.cart.items.add(self.item)

    @override_settings(RAZORPAY_KEY_ID='', RAZORPAY_KEY_SECRET='')
    def test_checkout_explains_missing_razorpay_configuration(self):
        response = self.client.get(reverse('checkout', args=['customer']))

        self.assertContains(response, 'Payments are not configured')
        self.assertNotContains(response, 'id="rzp-button"')

    def test_checkout_creates_order_using_paise(self):
        with patch('razorpay.Client') as razorpay_client:
            razorpay_client.return_value.order.create.return_value = {'id': 'order_test'}

            response = self.client.get(reverse('checkout', args=['customer']))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="rzp-button"')
        razorpay_client.return_value.order.create.assert_called_once_with(data={
            'amount': 1235,
            'currency': 'INR',
            'payment_capture': '1',
        })
        self.assertEqual(
            self.client.session['razorpay_checkout']['order_id'],
            'order_test',
        )

    def test_checkout_explains_razorpay_authentication_failure(self):
        import razorpay

        with patch('razorpay.Client') as razorpay_client:
            razorpay_client.return_value.order.create.side_effect = (
                razorpay.errors.BadRequestError('Authentication failed')
            )
            response = self.client.get(reverse('checkout', args=['customer']))

        self.assertContains(response, 'Razorpay authentication failed')
        self.assertNotContains(response, 'id="rzp-button"')

    def test_verified_captured_payment_clears_cart(self):
        session = self.client.session
        session['razorpay_checkout'] = {
            'username': 'customer',
            'order_id': 'order_test',
            'amount_paisa': 1235,
            'item_ids': [self.item.id],
        }
        session.save()

        with patch('razorpay.Client') as razorpay_client:
            client = razorpay_client.return_value
            client.payment.fetch.return_value = {
                'order_id': 'order_test',
                'amount': 1235,
                'status': 'captured',
            }
            response = self.client.post(
                reverse('verify_payment', args=['customer']),
                {
                    'razorpay_order_id': 'order_test',
                    'razorpay_payment_id': 'payment_test',
                    'razorpay_signature': 'signature_test',
                },
            )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response['Location'], reverse('orders', args=['customer']))
        receipt = self.client.get(reverse('orders', args=['customer']))
        self.assertTemplateUsed(receipt, 'delivery/orders.html')
        self.assertFalse(self.cart.items.exists())
        client.utility.verify_payment_signature.assert_called_once()

    def test_unverified_payment_does_not_clear_cart(self):
        import razorpay

        session = self.client.session
        session['razorpay_checkout'] = {
            'username': 'customer',
            'order_id': 'order_test',
            'amount_paisa': 1235,
            'item_ids': [self.item.id],
        }
        session.save()

        with patch('razorpay.Client') as razorpay_client:
            razorpay_client.return_value.utility.verify_payment_signature.side_effect = (
                razorpay.errors.SignatureVerificationError()
            )
            response = self.client.post(
                reverse('verify_payment', args=['customer']),
                {
                    'razorpay_order_id': 'order_test',
                    'razorpay_payment_id': 'payment_test',
                    'razorpay_signature': 'invalid',
                },
            )

        self.assertContains(response, 'Payment could not be verified')
        self.assertTrue(self.cart.items.exists())


class AdminSigninTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_user(
            username='restaurant-admin',
            password='test-password',
            is_staff=True,
        )

    def test_staff_signin_opens_admin_dashboard_and_management_pages(self):
        response = self.client.post(reverse('signin'), {
            'username': 'restaurant-admin',
            'password': 'test-password',
        })

        self.assertRedirects(response, reverse('admin_home'))
        self.assertEqual(
            self.client.get(reverse('open_add_restaurant')).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse('open_show_restaurant')).status_code,
            200,
        )

    def test_anonymous_user_cannot_open_restaurant_management_pages(self):
        response = self.client.get(reverse('open_add_restaurant'))

        self.assertRedirects(
            response,
            f"{reverse('open_signin')}?next={reverse('open_add_restaurant')}",
        )

    def test_staff_can_sign_in_and_submit_admin_form_with_csrf_checks(self):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse('open_signin'))
        response = client.post(
            reverse('signin'),
            {
                'username': 'restaurant-admin',
                'password': 'test-password',
                'csrfmiddlewaretoken': client.cookies['csrftoken'].value,
            },
        )
        self.assertRedirects(response, reverse('admin_home'))

        client.get(reverse('open_add_restaurant'))
        response = client.post(
            reverse('add_restaurant'),
            {
                'name': 'CSRF Test Restaurant',
                'picture': '',
                'cuisine': 'Test cuisine',
                'rating': '4.5',
                'csrfmiddlewaretoken': client.cookies['csrftoken'].value,
            },
        )

        self.assertRedirects(response, reverse('open_show_restaurant'))
        self.assertTrue(
            Restaurant.objects.filter(name='CSRF Test Restaurant').exists()
        )
