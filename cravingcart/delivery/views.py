from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlencode

import requests
import razorpay


from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import authenticate, login
from django.contrib import messages
from django.shortcuts import render, get_object_or_404, redirect
from django.http import HttpResponse, HttpResponseRedirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from .models import Customer, Restaurant, Item, Cart

from django.conf import settings

# Create your views here.
def index(request):
    return render(request, 'delivery/index.html')

def open_signin(request):
    return render(request, 'delivery/signin.html')

def open_signup(request):
    return render(request, 'delivery/signup.html')

def signup(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        email = request.POST.get('email')
        mobile = request.POST.get('mobile')
        address = request.POST.get('address')

        try:
            Customer.objects.get(username = username)
            return HttpResponse("Duplicate username!")
        except:
            Customer.objects.create(
                username = username,
                password = password,
                email = email,
                mobile = mobile,
                address = address,
            )
    return render(request, 'delivery/signin.html')


def signin(request):
    if request.method == "POST":
        username = request.POST.get("username")
        password = request.POST.get("password")

        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_staff:
            login(request, user)
            return redirect('admin_home')

        customer = Customer.objects.filter(
            username=username,
            password=password,
        ).first()

        if customer is not None:
            return redirect(
                f"{reverse('customer_home')}?"
                f"{urlencode({'username': customer.username})}"
            )

        return render(request, "delivery/signin.html", {
            "error": "Invalid username or password"
        })

    return render(request, "delivery/signin.html")
    
@staff_member_required(login_url='open_signin')
def admin_home(request):
    return render(request, 'delivery/admin_home.html')


@staff_member_required(login_url='open_signin')
def open_add_restaurant(request):
    return render(request, 'delivery/add_restaurant.html')

def customer_home(request):
    username = request.GET.get('username')
    return render(request, 'delivery/customer_home.html', {
        'username': username,
        'restaurantList': Restaurant.objects.all(),
    })

def customer_menu(request):
    return render(request, 'delivery/customer_menu.html', {
        'username': request.user.username
    })

@staff_member_required(login_url='open_signin')
def add_restaurant(request):
    if request.method == 'POST':
        name = request.POST.get('name')
        picture = request.POST.get('picture')
        cuisine = request.POST.get('cuisine')
        rating = request.POST.get('rating')
        
        try:
            Restaurant.objects.get(name = name)
            return HttpResponse("Duplicate restaurant!")
        except:
            Restaurant.objects.create(
                name = name,
                picture = picture,
                cuisine = cuisine,
                rating = rating,
            )
        return redirect('open_show_restaurant')
    return redirect('admin_home')

@staff_member_required(login_url='open_signin')
def open_show_restaurant(request):
    restaurantList = Restaurant.objects.all()
    return render(request, 'delivery/show_restaurants.html',{"restaurantList" : restaurantList})

@staff_member_required(login_url='open_signin')
def open_update_restaurant(request, restaurant_id):
    restaurant = Restaurant.objects.get(id = restaurant_id)
    return render(request, 'delivery/update_restaurant.html', {"restaurant" : restaurant})

@staff_member_required(login_url='open_signin')
def update_restaurant(request, restaurant_id):
    restaurant = Restaurant.objects.get(id = restaurant_id)
    if request.method == 'POST':
        name = request.POST.get('name')
        picture = request.POST.get('picture')
        cuisine = request.POST.get('cuisine')
        rating = request.POST.get('rating')
        
        restaurant.name = name
        restaurant.picture = picture
        restaurant.cuisine = cuisine
        restaurant.rating = rating

        restaurant.save()
        return redirect('open_show_restaurant')

    restaurantList = Restaurant.objects.all()
    return render(request, 'delivery/show_restaurants.html',{"restaurantList" : restaurantList})


@staff_member_required(login_url='open_signin')
def delete_restaurant(request, restaurant_id):
    restaurant = Restaurant.objects.get(id = restaurant_id)
    restaurant.delete()

    restaurantList = Restaurant.objects.all()
    return render(request, 'delivery/show_restaurants.html',{"restaurantList" : restaurantList})


@staff_member_required(login_url='open_signin')
def open_update_menu(request, restaurant_id):
    restaurant = Restaurant.objects.get(id = restaurant_id)
    itemList = restaurant.items.all()
    #itemList = Item.objects.all()
    return render(request, 'delivery/update_menu.html',{"itemList" : itemList, "restaurant" : restaurant})
    
@staff_member_required(login_url='open_signin')
def update_menu(request, restaurant_id):
    restaurant = Restaurant.objects.get(id = restaurant_id)
    
    if request.method == 'POST':
        name = request.POST.get('name')
        description = request.POST.get('description')
        price = request.POST.get('price')
        vegeterian = request.POST.get('vegeterian') == 'on'
        picture = request.POST.get('picture')
        
        try:
            Item.objects.get(name = name)
            return HttpResponse("Duplicate item!")
        except:
            Item.objects.create(
                restaurant = restaurant,
                name = name,
                description = description,
                price = price,
                vegeterian = vegeterian,
                picture = picture,
            )
        return redirect('admin_home')
    return redirect('admin_home')

def view_menu(request, restaurant_id, username):
    restaurant = Restaurant.objects.get(id = restaurant_id)
    itemList = restaurant.items.all()
    #itemList = Item.objects.all()
    return render(request, 'delivery/customer_menu.html'
                  ,{"itemList" : itemList,
                     "restaurant" : restaurant, 
                     "username":username})

@require_POST
def add_to_cart(request, item_id, username):
    item = Item.objects.get(id = item_id)
    customer = Customer.objects.get(username = username)

    cart, created = Cart.objects.get_or_create(customer = customer)

    cart.items.add(item)

    messages.success(request, f'{item.name} was added to your cart.')
    return redirect('view_menu', restaurant_id=item.restaurant_id, username=username)

def show_cart(request, username):
    customer = Customer.objects.get(username = username)
    cart = Cart.objects.filter(customer=customer).first()
    items = cart.items.all() if cart else []
    total_price = cart.total_price() if cart else 0

    return render(request, 'delivery/cart.html', {
        'customer' : customer,
        'username' : username,
        'itemList': items,
        'total_price': total_price,
    })


@require_POST
def remove_from_cart(request, item_id, username):
    customer = get_object_or_404(Customer, username=username)
    cart = get_object_or_404(Cart, customer=customer)
    item = get_object_or_404(cart.items, pk=item_id)

    cart.items.remove(item)
    messages.success(request, f'{item.name} was removed from your cart.')
    return redirect('show_cart', username=username)


# Checkout View
def checkout(request, username):
    # Fetch customer and their cart
    customer = get_object_or_404(Customer, username=username)
    cart = Cart.objects.filter(customer=customer).first()
    cart_items = cart.items.all() if cart else []
    total_price = sum(
        (Decimal(str(item.price)) for item in cart_items),
        Decimal('0.00'),
    ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

    if total_price == 0:
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'error': 'Your cart is empty!',
        })

    razorpay_key_id = getattr(settings, 'RAZORPAY_KEY_ID', '')
    razorpay_key_secret = getattr(settings, 'RAZORPAY_KEY_SECRET', '')

    if not razorpay_key_id or not razorpay_key_secret:
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'cart_items': cart_items,
            'total_price': total_price,
            'error': 'Payments are not configured. Set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET in the server environment, then restart the app.',
        })

    try:
        import razorpay
    except ImportError:
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'cart_items': cart_items,
            'total_price': total_price,
            'error': 'Razorpay is unavailable. Install the razorpay package.',
        })

    amount_paisa = int(total_price * 100)
    client = razorpay.Client(auth=(razorpay_key_id, razorpay_key_secret))
    try:
        order = client.order.create(data={
            'amount': amount_paisa,
            'currency': 'INR',
            'payment_capture': '1',
        })
    except razorpay.errors.BadRequestError as exc:
        detail = str(exc).strip()
        if 'authentication failed' in detail.lower():
            error = 'Razorpay authentication failed. Configure a valid matching Key ID and Key Secret from the same Razorpay account.'
        else:
            error = 'Razorpay rejected the checkout request. Check the order amount and payment configuration.'
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'customer': customer,
            'cart_items': cart_items,
            'total_price': total_price,
            'error': error,
        })
    except (
        razorpay.errors.GatewayError,
        razorpay.errors.ServerError,
        requests.exceptions.RequestException,
    ):
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'customer': customer,
            'cart_items': cart_items,
            'total_price': total_price,
            'error': 'Razorpay could not start checkout. Please try again shortly.',
        })

    request.session['razorpay_checkout'] = {
        'username': username,
        'order_id': order['id'],
        'amount_paisa': amount_paisa,
        'item_ids': [item.id for item in cart_items],
    }

    # Pass the order details to the frontend
    return render(request, 'delivery/checkout.html', {
        'username': username,
        'customer': customer,
        'cart_items': cart_items,
        'total_price': total_price,
        'razorpay_key_id': razorpay_key_id,
        'order_id': order['id'],
        'amount_paisa': amount_paisa,
    })


@require_POST
def verify_payment(request, username):
    customer = get_object_or_404(Customer, username=username)
    checkout_details = request.session.get('razorpay_checkout', {})
    payment_order_id = request.POST.get('razorpay_order_id')
    payment_id = request.POST.get('razorpay_payment_id')
    signature = request.POST.get('razorpay_signature')

    if (
        checkout_details.get('username') != username
        or checkout_details.get('order_id') != payment_order_id
        or not payment_id
        or not signature
    ):
        return HttpResponseRedirect(reverse('show_cart', args=[username]))

    try:
        import razorpay
    except ImportError:
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'error': 'Razorpay is unavailable. Install the project dependencies and try again.',
        })

    client = razorpay.Client(auth=(
        getattr(settings, 'RAZORPAY_KEY_ID', ''),
        getattr(settings, 'RAZORPAY_KEY_SECRET', ''),
    ))
    try:
        client.utility.verify_payment_signature({
            'razorpay_order_id': payment_order_id,
            'razorpay_payment_id': payment_id,
            'razorpay_signature': signature,
        })
    except razorpay.errors.SignatureVerificationError:
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'error': 'Payment could not be verified. Your cart has not been cleared.',
        })
    except (
        razorpay.errors.BadRequestError,
        razorpay.errors.GatewayError,
        razorpay.errors.ServerError,
        requests.exceptions.RequestException,
    ):
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'error': 'Razorpay is temporarily unavailable. Your cart has not been cleared.',
        })

    try:
        payment = client.payment.fetch(payment_id)
    except (
        razorpay.errors.BadRequestError,
        razorpay.errors.GatewayError,
        razorpay.errors.ServerError,
        requests.exceptions.RequestException,
    ):
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'error': 'Razorpay could not confirm the payment status. Your cart has not been cleared.',
        })

    if (
        payment.get('order_id') != payment_order_id
        or payment.get('amount') != checkout_details.get('amount_paisa')
        or payment.get('status') != 'captured'
    ):
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'error': 'Payment is not captured for this order yet. Your cart has not been cleared.',
        })

    cart = Cart.objects.filter(customer=customer).first()
    cart_items = list(cart.items.all()) if cart else []
    item_ids = [item.id for item in cart_items]
    total_price = sum(
        (Decimal(str(item.price)) for item in cart_items),
        Decimal('0.00'),
    ).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    if (
        not cart_items
        or set(item_ids) != set(checkout_details.get('item_ids', []))
        or int(total_price * 100) != checkout_details.get('amount_paisa')
    ):
        return render(request, 'delivery/checkout.html', {
            'username': username,
            'error': 'Your cart changed during checkout. Payment was received, but the order needs support review.',
        }, status=409)

    cart.items.clear()
    request.session.pop('razorpay_checkout', None)
    request.session['verified_order'] = {
        'username': username,
        'total_price': str(total_price),
    }

    return redirect('orders', username=username)


# Orders Page
def orders(request, username):
    verified_order = request.session.pop('verified_order', None)
    if not verified_order or verified_order.get('username') != username:
        return HttpResponseRedirect(reverse('show_cart', args=[username]))

    customer = get_object_or_404(Customer, username=username)
    return render(request, 'delivery/orders.html', {
        'username': username,
        'customer': customer,
        'total_price': Decimal(verified_order['total_price']),
    })