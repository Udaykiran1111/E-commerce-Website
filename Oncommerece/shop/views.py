from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.db.models import Sum
from .models import Product, Category, Cart, Order, OrderItem
from .forms import UserRegisterForm, ProductForm, CategoryForm, CheckoutForm


# =========================
# Helper: Admin Check
# =========================
def is_staff_user(user):
    return user.is_authenticated and user.is_staff


# =========================
# Public Views
# =========================
def home(request):
    categories = Category.objects.all()
    products = Product.objects.all()[:8]
    return render(request, 'shop/home.html', {
        'categories': categories,
        'products': products
    })


def product_list(request):
    category_id = request.GET.get('category')

    if category_id:
        products = Product.objects.filter(category_id=category_id)
        selected_category = Category.objects.get(id=category_id)
    else:
        products = Product.objects.all()
        selected_category = None

    categories = Category.objects.all()
    return render(request, 'shop/products.html', {
        'products': products,
        'categories': categories,
        'selected_category': selected_category
    })


def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk)
    related_products = Product.objects.filter(
        category=product.category
    ).exclude(pk=pk)[:4]

    return render(request, 'shop/product_detail.html', {
        'product': product,
        'related_products': related_products
    })


# =========================
# Authentication Views
# =========================
def register_view(request):
    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, 'Registration successful!')
            return redirect('home')
    else:
        form = UserRegisterForm()

    return render(request, 'shop/register.html', {'form': form})


def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')

        user = authenticate(request, username=username, password=password)
        if user:
            login(request, user)

            next_url = request.GET.get('next')

            # ✅ FIX: role-based redirect
            if user.is_staff:
                return redirect(next_url or 'admin_dashboard')
            else:
                return redirect('home')

        else:
            messages.error(request, 'Invalid username or password')

    return render(request, 'shop/login.html')


def logout_view(request):
    logout(request)
    return redirect('home')


# =========================
# Cart Views
# =========================
@login_required
def cart_view(request):
    cart_items = Cart.objects.filter(user=request.user)
    total = sum(item.get_total() for item in cart_items)

    return render(request, 'shop/cart.html', {
        'cart_items': cart_items,
        'total': total
    })


@login_required
def add_to_cart(request, pk):
    product = get_object_or_404(Product, pk=pk)
    cart_item, created = Cart.objects.get_or_create(
        user=request.user,
        product=product
    )

    if not created:
        cart_item.quantity += 1
        cart_item.save()

    messages.success(request, f'{product.name} added to cart!')
    return redirect('product_detail', pk=pk)


@login_required
def update_cart(request, pk):
    cart_item = get_object_or_404(Cart, pk=pk, user=request.user)
    action = request.POST.get('action')

    if action == 'increase':
        cart_item.quantity += 1
        cart_item.save()
    elif action == 'decrease':
        if cart_item.quantity > 1:
            cart_item.quantity -= 1
            cart_item.save()
        else:
            cart_item.delete()
    elif action == 'remove':
        cart_item.delete()

    return redirect('cart')


# =========================
# Checkout & Orders
# =========================
@login_required
def checkout_view(request):
    cart_items = Cart.objects.filter(user=request.user)
    if not cart_items:
        messages.warning(request, 'Your cart is empty!')
        return redirect('cart')

    total = sum(item.get_total() for item in cart_items)

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            order = Order.objects.create(
                user=request.user,
                full_name=form.cleaned_data['full_name'],
                email=form.cleaned_data['email'],
                phone=form.cleaned_data['phone'],
                address=form.cleaned_data['address'],
                city=form.cleaned_data['city'],
                postal_code=form.cleaned_data['postal_code'],
                total_amount=total
            )

            for item in cart_items:
                OrderItem.objects.create(
                    order=order,
                    product=item.product,
                    quantity=item.quantity,
                    price=item.product.price
                )

            cart_items.delete()
            messages.success(request, 'Order placed successfully!')
            return redirect('order_success', order_id=order.id)
    else:
        form = CheckoutForm()

    return render(request, 'shop/checkout.html', {
        'form': form,
        'cart_items': cart_items,
        'total': total
    })


@login_required
def order_success(request, order_id):
    order = get_object_or_404(Order, id=order_id, user=request.user)
    return render(request, 'shop/order_success.html', {'order': order})


@login_required
def my_orders(request):
    orders = Order.objects.filter(user=request.user)
    return render(request, 'shop/my_orders.html', {'orders': orders})


# =========================
# Admin Dashboard Views
# =========================
@login_required
@user_passes_test(is_staff_user)
def admin_dashboard(request):
    return render(request, 'shop/admin/dashboard.html', {
        'total_products': Product.objects.count(),
        'total_orders': Order.objects.count(),
        'pending_orders': Order.objects.filter(status='pending').count(),
        'total_sales': Order.objects.aggregate(
            Sum('total_amount')
        )['total_amount__sum'] or 0,
        'recent_orders': Order.objects.all()[:5]
    })


@login_required
@user_passes_test(is_staff_user)
def admin_products(request):
    products = Product.objects.all().order_by('-created_at')
    return render(request, 'shop/admin/products.html', {'products': products})


@login_required
@user_passes_test(is_staff_user)
def admin_add_product(request):
    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, 'Product added successfully!')
            return redirect('admin_products')
    else:
        form = ProductForm()

    return render(request, 'shop/admin/add_product.html', {
        'form': form,
        'categories': Category.objects.all()
    })


@login_required
@user_passes_test(is_staff_user)
def admin_edit_product(request, pk):
    product = get_object_or_404(Product, pk=pk)

    if request.method == 'POST':
        form = ProductForm(request.POST, request.FILES, instance=product)
        if form.is_valid():
            form.save()
            messages.success(request, 'Product updated successfully!')
            return redirect('admin_products')
    else:
        form = ProductForm(instance=product)

    return render(request, 'shop/admin/edit_product.html', {
        'form': form,
        'product': product,
        'categories': Category.objects.all()
    })


@login_required
@user_passes_test(is_staff_user)
def admin_delete_product(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.delete()
    messages.success(request, 'Product deleted successfully!')
    return redirect('admin_products')
# =========================
# Admin Categories
# =========================
@login_required
@user_passes_test(is_staff_user)
def admin_categories(request):
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Category added successfully!')
            return redirect('admin_categories')
    else:
        form = CategoryForm()

    categories = Category.objects.all()
    return render(request, 'shop/admin/categories.html', {
        'form': form,
        'categories': categories
    })


@login_required
@user_passes_test(is_staff_user)
def admin_delete_category(request, pk):
    category = get_object_or_404(Category, pk=pk)
    category.delete()
    messages.success(request, 'Category deleted successfully!')
    return redirect('admin_categories')


# =========================
# Admin Orders
# =========================
@login_required
@user_passes_test(is_staff_user)
def admin_orders(request):
    orders = Order.objects.all().order_by('-created_at')
    return render(request, 'shop/admin/orders.html', {
        'orders': orders
    })


@login_required
@user_passes_test(is_staff_user)
def admin_order_detail(request, pk):
    order = get_object_or_404(Order, pk=pk)

    if request.method == 'POST':
        status = request.POST.get('status')
        order.status = status
        order.save()
        messages.success(request, 'Order status updated!')
        return redirect('admin_order_detail', pk=pk)

    return render(request, 'shop/admin/order_detail.html', {
        'order': order
    })
