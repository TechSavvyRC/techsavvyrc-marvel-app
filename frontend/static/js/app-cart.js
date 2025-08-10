/**
 * Unified E-Commerce Cart Script
 * Key Fixes:
 * 1. Centralized currency handling
 * 2. Fixed async cart operations
 * 3. Event delegation for dynamic elements
 * 4. Error-resistant API calls
 */

const RATES = { USD: 1.0, EUR: 0.92, INR: 83.0 };
let currentCurrency = localStorage.getItem('currency') || 'USD';

// ======================
// CORE FUNCTIONALITY
// ======================

/**
 * Formats prices based on selected currency
 * @param {string} currency - Currency code (USD, EUR, INR)
 */
function formatPrices(currency) {
    const rate = RATES[currency] || 1.0;
    let symbol = '$';
    if (currency === 'EUR') symbol = '€';
    if (currency === 'INR') symbol = '₹';

    // Update product prices
    document.querySelectorAll('.price:not([data-usd])').forEach(el => {
        const usdText = el.textContent.replace(/[^0-9.]/g, '');
        el.dataset.usd = parseFloat(usdText) || 0;
    });

    // Update cart-specific elements
    document.querySelectorAll('[data-usd]').forEach(el => {
        const usd = parseFloat(el.dataset.usd);
        el.textContent = symbol + (usd * rate).toFixed(2);
    });

    // Update cart total if exists
    const totalEl = document.getElementById('cart-total-usd');
    if (totalEl) {
        const totalUsd = [...document.querySelectorAll('[data-subtotal-usd]')]
            .reduce((sum, el) => sum + parseFloat(el.dataset.subtotalUsd), 0);
        totalEl.textContent = symbol + (totalUsd * rate).toFixed(2);
    }
}

/**
 * Initializes currency selector
 */
function initCurrency() {
    const currencySelect = document.getElementById('currency');
    if (!currencySelect) return;

    // Populate options if empty
    if (!currencySelect.options.length) {
        const currencies = JSON.parse(currencySelect.dataset.options || '[]');
        currencies.forEach(currency => {
            const option = new Option(currency, currency);
            currencySelect.add(option);
        });
    }

    // Set initial value and event listener
    currencySelect.value = currentCurrency;
    currencySelect.addEventListener('change', (e) => {
        currentCurrency = e.target.value;
        localStorage.setItem('currency', currentCurrency);
        formatPrices(currentCurrency);
    });

    formatPrices(currentCurrency);
}

/**
 * Updates cart badge count
 */
window.updateCartCount = async function() {
    try {
        const userId = document.body.dataset.userId || 1;
        const response = await fetch(`/api/cart/count?user_id=${userId}`, {
            cache: 'no-store'
        });
        
        if (response.ok) {
            const { count } = await response.json();
            document.getElementById('cart-count').textContent = count || 0;
        }
    } catch (error) {
        console.error('Cart count update failed:', error);
        // DOM fallback
        const total = [...document.querySelectorAll('.qty-input')]
            .reduce((sum, input) => sum + (parseInt(input.value) || 0), 0);
        document.getElementById('cart-count').textContent = total;
    }
};

// ======================
// EVENT HANDLERS
// ======================

/**
 * Handles "Add to Cart" actions
 * @param {Event} e - Click event
 */
async function handleAddToCart(e) {
    const button = e.target.closest('.add-to-cart');
    if (!button) return;

    const product = JSON.parse(button.dataset.product);
    const quantity = parseInt(
        document.getElementById('qty')?.value || button.dataset.qty || 1
    );

    try {
        const response = await fetch('/api/cart/add', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                user_id: document.body.dataset.userId || 1,
                item: {
                    product_id: product.id,
                    qty: quantity,
                    price: product.price
                }
            })
        });

        if (!response.ok) {
            const error = await response.text();
            throw new Error(error || 'Add to cart failed');
        }

        await window.updateCartCount();
        alert('Added to cart successfully!');
    } catch (error) {
        console.error('Add to cart error:', error);
        alert(`Failed to add item: ${error.message}`);
    }
}

/**
 * Handles cart item updates (quantity/removal)
 * @param {Event} e - Click event
 */
async function handleCartUpdate(e) {
    const itemEl = e.target.closest('.list-group-item');
    if (!itemEl) return;

    const item = JSON.parse(itemEl.dataset.item);
    const priceEl = itemEl.querySelector('.item-price');
    const subtotalEl = itemEl.querySelector('.item-subtotal');
    const qtyInput = itemEl.querySelector('.qty-input');

    // Quantity adjustment
    if (e.target.classList.contains('inc-qty')) {
        qtyInput.value = parseInt(qtyInput.value) + 1;
    } else if (e.target.classList.contains('dec-qty')) {
        if (qtyInput.value > 1) qtyInput.value -= 1;
    }

    // Removal
    if (e.target.classList.contains('remove-btn')) {
        if (!confirm('Remove item from cart?')) return;
        try {
            await fetch('/api/cart/remove', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    user_id: document.body.dataset.userId || 1,
                    product_id: item.product_id
                })
            });
            itemEl.remove();
        } catch (error) {
            alert('Failed to remove item');
        }
    }

    // Update subtotal
    if (qtyInput) {
        const price = parseFloat(priceEl.dataset.usd);
        const qty = parseInt(qtyInput.value);
        subtotalEl.dataset.usd = (price * qty).toFixed(2);
        subtotalEl.dataset.subtotalUsd = (price * qty).toFixed(2); // For total calc
    }

    // Sync to server
    if (qtyInput && e.target !== qtyInput) {
        await fetch('/api/cart/update', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                user_id: document.body.dataset.userId || 1,
                product_id: item.product_id,
                qty: parseInt(qtyInput.value)
            })
        });
    }

    formatPrices(currentCurrency);
    await window.updateCartCount();
}

// ======================
// INITIALIZATION
// ======================

document.addEventListener('DOMContentLoaded', () => {
    // Initialize currency system
    initCurrency();
    
    // Set up event delegation
    document.body.addEventListener('click', async (e) => {
        if (e.target.matches('.add-to-cart, .inc-qty, .dec-qty, .remove-btn')) {
            if (e.target.classList.contains('add-to-cart')) {
                await handleAddToCart(e);
            } else {
                await handleCartUpdate(e);
            }
        }
    });

    // Handle quantity input changes
    document.getElementById('cart-list')?.addEventListener('change', (e) => {
        if (e.target.classList.contains('qty-input')) {
            handleCartUpdate(e);
        }
    });

    // Initialize cart count
    window.updateCartCount();
});
