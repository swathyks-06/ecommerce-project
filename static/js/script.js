// ---------- Auto-dismiss flash messages after 4 seconds ----------
document.addEventListener('DOMContentLoaded', function () {
    const alerts = document.querySelectorAll('.alert');
    alerts.forEach(function (alert) {
        setTimeout(function () {
            alert.classList.remove('show');
            alert.classList.add('fade');
            setTimeout(function () {
                alert.remove();
            }, 300);
        }, 4000);
    });
});

// ---------- Confirm before deleting a product (admin) ----------
function confirmDelete(productName) {
    return confirm('Are you sure you want to delete "' + productName + '"? This action cannot be undone.');
}

// ---------- Confirm before removing a cart item ----------
function confirmRemove() {
    return confirm('Remove this item from your cart?');
}

// ---------- Prevent quantity input from going below 1 ----------
document.addEventListener('DOMContentLoaded', function () {
    const quantityInputs = document.querySelectorAll('.quantity-input');
    quantityInputs.forEach(function (input) {
        input.addEventListener('change', function () {
            if (parseInt(input.value) < 1 || isNaN(parseInt(input.value))) {
                input.value = 1;
            }
        });
    });
});
