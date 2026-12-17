"""Centralized multi-language translation dictionary and request localization helpers."""

import re

from fastapi import Request

SUPPORTED_LANGUAGES = ("en", "hi", "mr")
DEFAULT_LANGUAGE = "en"
LANG_COOKIE_NAME = "am_lang"

LANGUAGE_LABELS: dict[str, str] = {
    "en": "EN",
    "hi": "हिंदी",
    "mr": "मराठी",
}


TRANSLATIONS: dict[str, dict[str, str]] = {
    "en": {
        # Navbar & Footer
        "nav.language": "Language",
        "nav.search_placeholder": "Search grocery, hardware, gift items...",
        "nav.search_label": "Search products",
        "nav.search_btn": "Search",
        "nav.wishlist": "Wishlist",
        "nav.cart": "Shopping Cart",
        "nav.cart_short": "Cart",
        "nav.profile": "Customer Profile",
        "nav.my_profile": "My Profile",
        "nav.my_orders": "My Orders",
        "nav.saved_wishlist": "Saved Wishlist",
        "nav.logout": "Logout",
        "nav.login": "Login",
        "nav.register": "Register",
        "nav.home": "Home",
        "nav.brand_tagline": "Your trusted single-seller store for Grocery, Hardware & Gifts.",
        "nav.categories": "Categories",
        "nav.track_orders": "Track Orders",
        # Home
        "home.title": "Apna Market — Fresh Grocery, Hardware & Gifts",
        "home.promotional_offers": "Promotional Offers",
        "home.banner_badge": "WELCOME TO APNA MARKET",
        "home.banner_title": "Daily Grocery, Hardware & Gifts",
        "home.banner_subtitle": "Fresh arrivals, verified quality, fast delivery & Razorpay / COD checkout.",
        "home.banner_alt": "Apna Market Offers",
        "home.shop_by_category_cta": "Shop by Category →",
        "home.shop_deals": "Shop Deals →",
        "home.prev_banner": "Previous banner",
        "home.next_banner": "Next banner",
        "home.shop_by_category": "Shop by Category",
        "home.pick_category": "Pick a category to explore products",
        "home.item_singular": "item",
        "home.item_plural": "items",
        "home.coming_soon": "Storefront Catalog Coming Soon",
        "home.coming_soon_desc": "Categories added by the store administrator will appear here.",
        # Catalog / Search / Category pages
        "catalog.products_title": "Products",
        "catalog.products_found": "{total} product(s) found",
        "catalog.save_wishlist": "Save to Wishlist",
        "catalog.save_wishlist_aria": "Save {name} to wishlist",
        "catalog.add_to_cart": "Add to Cart",
        "catalog.out_of_stock": "Out of Stock",
        "catalog.details": "Details",
        "catalog.place_order": "Place Order",
        "catalog.off_badge": "{pct}% OFF",
        "catalog.no_products": "No matching products found",
        "catalog.no_products_desc": "Try adjusting your search keywords or browsing another category.",
        "catalog.browse_categories": "Browse Categories",
        "catalog.search_prefix": "Search",
        # Product Detail
        "product.sku": "SKU",
        "product.save_pct": "Save {pct}%",
        "product.in_stock_many": "In Stock ({count} available)",
        "product.hurry_left": "Hurry! Only {count} left",
        "product.out_of_stock": "Out of Stock",
        "product.default_desc": "Quality verified product from Apna Market.",
        "product.qty": "Qty:",
        "product.add_to_cart": "Add to Cart",
        "product.place_order": "Place Order",
        "product.unavailable": "Currently Unavailable",
        "product.save_wishlist": "♥ Save to Wishlist",
        "product.related_in": "Related Products in {category}",
        # Cart
        "cart.title": "Shopping Cart",
        "cart.stock_limit_msg": "Only {count} in stock. Please reduce quantity.",
        "cart.remove": "Remove",
        "cart.order_summary": "Order Summary",
        "cart.total_mrp": "Total MRP",
        "cart.product_discount": "Product Discount",
        "cart.cart_subtotal": "Cart Subtotal",
        "cart.shipping_charge": "Shipping Charge",
        "cart.not_applicable": "Not applicable",
        "cart.final_payable": "Final Payable",
        "cart.min_order_title": "Minimum order amount is {amount}.",
        "cart.min_order_add_place": "Add {remaining} more to confirm your order.",
        "cart.proceed_checkout": "Proceed to Checkout",
        "cart.proceed_checkout_arrow": "Proceed to Checkout →",
        "cart.stock_issue_checkout": "Some items exceed available stock. Adjust quantities before checkout.",
        "cart.empty_title": "Your Shopping Cart is Empty",
        "cart.empty_desc": "Add fresh Grocery, Hardware, or Gift items to begin checkout.",
        "cart.continue_shopping": "Continue Shopping",
        # Checkout
        "checkout.title": "Checkout — Apna Market",
        "checkout.heading": "Secure Checkout",
        "checkout.empty_title": "Your cart is empty",
        "checkout.shop_now": "Shop Now",
        "checkout.step_address": "1. Select Delivery Address",
        "checkout.add_new_address": "+ Add New Address",
        "checkout.no_saved_addr": "No saved delivery address yet. Please add one below.",
        "checkout.add_addr_heading": "Add Delivery Address",
        "checkout.full_name": "Full Name",
        "checkout.mobile": "Mobile Number",
        "checkout.addr_line1": "Address Line 1",
        "checkout.addr_line2": "Address Line 2",
        "checkout.landmark": "Landmark",
        "checkout.city": "City",
        "checkout.state": "State",
        "checkout.pincode": "PIN Code",
        "checkout.save_addr": "Save Address",
        "checkout.step_payment": "2. Payment Method",
        "checkout.rzp_title": "Online Payment (Razorpay)",
        "checkout.rzp_desc": "UPI, Cards, NetBanking & Wallets (Verified securely on backend)",
        "checkout.cod_title": "Cash on Delivery (COD)",
        "checkout.cod_desc": "Pay in cash or UPI when your order arrives",
        "checkout.online_disabled_msg": "Online payment is temporarily unavailable. Please choose Cash on Delivery.",
        "checkout.delivery_notes": "Delivery Instructions (Optional)",
        "checkout.notes_placeholder": "Call before arriving...",
        "checkout.order_summary": "Order Summary",
        "checkout.total_mrp": "Total MRP",
        "checkout.savings": "Savings",
        "checkout.cart_subtotal": "Cart Subtotal",
        "checkout.shipping_charge": "Shipping Charge",
        "checkout.not_applicable": "Not applicable",
        "checkout.final_payable": "Final Payable",
        "checkout.min_order_title": "Minimum order amount is {amount}.",
        "checkout.min_order_add_confirm": "Add {remaining} more to confirm your order.",
        "checkout.place_order": "Place Order",
        "checkout.stock_unavailable": "Requested quantity is currently unavailable in stock.",
        # Orders History
        "orders.title": "My Orders — Apna Market",
        "orders.heading": "My Order History",
        "orders.order_prefix": "Order #",
        "orders.placed_on": "Placed on",
        "orders.method": "Method:",
        "orders.payment": "Payment:",
        "orders.products_ordered": "Products Ordered",
        "orders.item_singular": "item",
        "orders.item_plural": "items",
        "orders.qty": "Qty:",
        "orders.item_total": "Item Total",
        "orders.no_items": "No product items recorded for this order.",
        "orders.subtotal_label": "Subtotal:",
        "orders.shipping_label": "Shipping Charge:",
        "orders.total_label": "Total:",
        "orders.otp_heading": "Delivery Confirmation OTP",
        "orders.otp_sent_to": "(sent to {mobile}):",
        "orders.otp_share_before": "Share this PIN with our delivery partner ",
        "orders.otp_share_strong": "only after receiving your order",
        "orders.otp_waiting": "Delivery Confirmation OTP will appear here once the store marks your order as ",
        "orders.otp_waiting_or": " (or sends the Delivery OTP).",
        "orders.otp_verified_prefix": "Delivery confirmed via mobile OTP on",
        "orders.deliver_to": "Deliver to:",
        "orders.cancel_order": "Cancel Order",
        "orders.empty_title": "No Orders Placed Yet",
        "orders.empty_desc": "Browse our store and place your first order!",
        "orders.start_shopping": "Start Shopping",
        "orders.method_cod": "COD",
        "orders.method_razorpay": "RAZORPAY",
        # Order & Payment Statuses
        "status.pending": "Pending",
        "status.confirmed": "Confirmed",
        "status.processing": "Processing",
        "status.shipped": "Shipped",
        "status.delivered": "Delivered",
        "status.cancelled": "Cancelled",
        "payment_status.pending": "pending",
        "payment_status.cod_pending": "cod_pending",
        "payment_status.created": "created",
        "payment_status.paid": "paid",
        "payment_status.failed": "failed",
        "payment_status.refunded": "refunded",
        # Wishlist
        "wishlist.title": "My Wishlist — Apna Market",
        "wishlist.heading": "My Wishlist",
        "wishlist.move_to_cart": "Move to Cart",
        "wishlist.out_of_stock": "Out of Stock",
        "wishlist.remove": "Remove",
        "wishlist.empty_title": "Your Wishlist is Empty",
        "wishlist.empty_desc": "Tap the heart icon on any product to save it for later.",
        "wishlist.explore_categories": "Explore Categories",
        # Profile
        "profile.title": "My Profile — Apna Market",
        "profile.heading": "My Profile & Addresses",
        "profile.personal_info": "Personal Information",
        "profile.email_verified": "Email Verified",
        "profile.verify_email_cta": "Verify Email OTP →",
        "profile.full_name": "Full Name",
        "profile.email": "Email",
        "profile.mobile": "Mobile Number",
        "profile.save_changes": "Save Changes",
        "profile.change_password": "Change Password",
        "profile.current_password": "Current Password",
        "profile.new_password": "New Password",
        "profile.confirm_new_password": "Confirm New Password",
        "profile.update_password": "Update Password",
        "profile.delivery_addresses": "Delivery Addresses",
        "profile.default_badge": "Default",
        "profile.delete": "Delete",
        "profile.no_addresses": "No saved addresses yet.",
        "profile.add_new_address": "Add New Address",
        "profile.recipient_name": "Recipient Name",
        "profile.mobile_short": "Mobile",
        "profile.addr_line1": "Address Line 1",
        "profile.city": "City",
        "profile.state": "State",
        "profile.pincode": "PIN Code",
        "profile.type": "Type",
        "profile.type_home": "Home",
        "profile.type_work": "Work",
        "profile.type_other": "Other",
        "profile.add_address": "Add Address",
        "profile.view_orders": "View My Orders →",
        "profile.logout": "Logout",
        # Auth Pages
        "auth.login_title": "Customer Login — Apna Market",
        "auth.login_heading": "Welcome Back",
        "auth.login_subtitle": "Sign in to your Apna Market customer account.",
        "auth.email_label": "Email Address",
        "auth.email_placeholder": "you@example.com",
        "auth.password_label": "Password",
        "auth.password_placeholder": "Enter password",
        "auth.login_btn": "Login",
        "auth.forgot_password_link": "Forgot password?",
        "auth.verify_otp_link": "Verify Email OTP",
        "auth.new_here": "New to Apna Market?",
        "auth.create_account_link": "Create an account",
        "auth.register_title": "Create Account — Apna Market",
        "auth.register_heading": "Create Customer Account",
        "auth.register_subtitle": "Register to shop Grocery, Hardware & Gifts.",
        "auth.full_name": "Full Name",
        "auth.name_placeholder": "Aarav Sharma",
        "auth.mobile_label": "Mobile Number",
        "auth.password_rules": "Password (min 8 chars, letters + digits)",
        "auth.confirm_password": "Confirm Password",
        "auth.register_btn": "Register & Send Email OTP",
        "auth.already_registered": "Already registered?",
        "auth.login_link": "Log in",
        "auth.verify_title": "Verify Email OTP — Apna Market",
        "auth.verify_heading": "Verify Your Email",
        "auth.verify_subtitle": "Enter the 6-digit OTP sent to your registered email address.",
        "auth.otp_label": "6-Digit OTP",
        "auth.verify_btn": "Verify Email",
        "auth.resend_btn": "Resend OTP",
        "auth.forgot_title": "Reset Password — Apna Market",
        "auth.forgot_heading": "Forgot & Reset Password",
        "auth.forgot_subtitle": "Request an OTP via email, then set a new password.",
        "auth.registered_email": "Registered Email",
        "auth.send_reset_otp": "Send Password Reset OTP",
        "auth.new_password": "New Password",
        "auth.confirm_new_password": "Confirm New Password",
        "auth.reset_btn": "Reset Password",
        # Client JS runtime messages
        "js.request_failed": "Request failed",
        "js.added_to_cart": "Added to cart!",
        "js.login_to_add_cart": "Please log in to add items to your cart.",
        "js.removed_from_wishlist": "Removed from wishlist.",
        "js.saved_to_wishlist": "Saved to wishlist!",
        "js.login_to_save_wishlist": "Please log in to save items to your wishlist.",
        "js.select_address": "Please select or add a delivery address.",
        "js.rzp_load_failed": "Razorpay checkout library failed to load.",
        "js.payment_verify_failed": "Payment verification failed: ",
        "js.payment_failed": "Payment failed. You can retry checkout.",
        "js.confirm_cancel_order": "Are you sure you want to cancel this order?",
        "js.enter_email_first": "Enter your email first.",
        "js.redirecting_login": "Redirecting to login...",
        "js.profile_updated": "Profile updated successfully.",
        "js.password_updated": "Password updated successfully.",
        "js.lang_change_failed": "Unable to switch language right now.",
    },
    "hi": {
        # Navbar & Footer
        "nav.language": "भाषा",
        "nav.search_placeholder": "किराना, हार्डवेयर, उपहार खोजें...",
        "nav.search_label": "उत्पाद खोजें",
        "nav.search_btn": "खोजें",
        "nav.wishlist": "इच्छा-सूची",
        "nav.cart": "शॉपिंग कार्ट",
        "nav.cart_short": "कार्ट",
        "nav.profile": "ग्राहक प्रोफ़ाइल",
        "nav.my_profile": "मेरी प्रोफ़ाइल",
        "nav.my_orders": "मेरे ऑर्डर",
        "nav.saved_wishlist": "सहेजी गई इच्छा-सूची",
        "nav.logout": "लॉगआउट",
        "nav.login": "लॉगिन",
        "nav.register": "रजिस्टर करें",
        "nav.home": "होम",
        "nav.brand_tagline": "किराना, हार्डवेयर और उपहार के लिए आपका विश्वसनीय स्टोर।",
        "nav.categories": "श्रेणियाँ",
        "nav.track_orders": "ऑर्डर ट्रैक करें",
        # Home
        "home.title": "Apna Market — ताज़ा किराना, हार्डवेयर और उपहार",
        "home.promotional_offers": "विशेष ऑफ़र",
        "home.banner_badge": "APNA MARKET में स्वागत है",
        "home.banner_title": "दैनिक किराना, हार्डवेयर और उपहार",
        "home.banner_subtitle": "ताज़ा उत्पाद, प्रमाणित गुणवत्ता, तेज़ डिलीवरी और Razorpay / COD सुविधा।",
        "home.banner_alt": "Apna Market ऑफ़र",
        "home.shop_by_category_cta": "श्रेणी के अनुसार देखें →",
        "home.shop_deals": "ऑफ़र देखें →",
        "home.prev_banner": "पिछला बैनर",
        "home.next_banner": "अगला बैनर",
        "home.shop_by_category": "श्रेणी के अनुसार खरीदें",
        "home.pick_category": "उत्पाद देखने के लिए एक श्रेणी चुनें",
        "home.item_singular": "उत्पाद",
        "home.item_plural": "उत्पाद",
        "home.coming_soon": "कैटलॉग जल्द ही आ रहा है",
        "home.coming_soon_desc": "स्टोर एडमिन द्वारा जोड़ी गई श्रेणियाँ यहाँ दिखाई देंगी।",
        # Catalog
        "catalog.products_title": "उत्पाद",
        "catalog.products_found": "{total} उत्पाद मिले",
        "catalog.save_wishlist": "इच्छा-सूची में सहेजें",
        "catalog.save_wishlist_aria": "{name} को इच्छा-सूची में सहेजें",
        "catalog.add_to_cart": "कार्ट में जोड़ें",
        "catalog.out_of_stock": "स्टॉक समाप्त",
        "catalog.details": "विवरण",
        "catalog.place_order": "ऑर्डर करें",
        "catalog.off_badge": "{pct}% छूट",
        "catalog.no_products": "कोई मिलता-जुलता उत्पाद नहीं मिला",
        "catalog.no_products_desc": "कृपया खोज शब्द बदलें या दूसरी श्रेणी देखें।",
        "catalog.browse_categories": "श्रेणियाँ देखें",
        "catalog.search_prefix": "खोज",
        # Product Detail
        "product.sku": "SKU",
        "product.save_pct": "{pct}% बचाएं",
        "product.in_stock_many": "स्टॉक में उपलब्ध ({count} उपलब्ध)",
        "product.hurry_left": "जल्दी करें! केवल {count} बचे हैं",
        "product.out_of_stock": "स्टॉक समाप्त",
        "product.default_desc": "Apna Market का गुणवत्ता-जाँचा गया उत्पाद।",
        "product.qty": "मात्रा:",
        "product.add_to_cart": "कार्ट में जोड़ें",
        "product.place_order": "ऑर्डर करें",
        "product.unavailable": "फिलहाल अनुपलब्ध",
        "product.save_wishlist": "♥ इच्छा-सूची में सहेजें",
        "product.related_in": "{category} में संबंधित उत्पाद",
        # Cart
        "cart.title": "शॉपिंग कार्ट",
        "cart.stock_limit_msg": "स्टॉक में केवल {count} उपलब्ध हैं। कृपया मात्रा कम करें।",
        "cart.remove": "हटाएं",
        "cart.order_summary": "ऑर्डर सारांश",
        "cart.total_mrp": "कुल MRP",
        "cart.product_discount": "उत्पाद छूट",
        "cart.cart_subtotal": "कार्ट उप-योग",
        "cart.shipping_charge": "डिलीवरी शुल्क",
        "cart.not_applicable": "लागू नहीं",
        "cart.final_payable": "कुल देय राशि",
        "cart.min_order_title": "न्यूनतम ऑर्डर राशि {amount} है।",
        "cart.min_order_add_place": "अपना ऑर्डर कन्फर्म करने के लिए {remaining} और जोड़ें।",
        "cart.proceed_checkout": "चेकआउट पर जाएं",
        "cart.proceed_checkout_arrow": "चेकआउट पर जाएं →",
        "cart.stock_issue_checkout": "कुछ उत्पाद उपलब्ध स्टॉक से अधिक हैं। कृपया मात्रा सुधारें।",
        "cart.empty_title": "आपका कार्ट खाली है",
        "cart.empty_desc": "खरीदारी शुरू करने के लिए किराना, हार्डवेयर या उपहार जोड़ें।",
        "cart.continue_shopping": "खरीदारी जारी रखें",
        # Checkout
        "checkout.title": "चेकआउट — Apna Market",
        "checkout.heading": "सुरक्षित चेकआउट",
        "checkout.empty_title": "आपका कार्ट खाली है",
        "checkout.shop_now": "अभी खरीदें",
        "checkout.step_address": "1. डिलीवरी पता चुनें",
        "checkout.add_new_address": "+ नया पता जोड़ें",
        "checkout.no_saved_addr": "अभी कोई सहेजा गया पता नहीं है। नीचे नया पता जोड़ें।",
        "checkout.add_addr_heading": "डिलीवरी पता जोड़ें",
        "checkout.full_name": "पूरा नाम",
        "checkout.mobile": "मोबाइल नंबर",
        "checkout.addr_line1": "पता पंक्ति 1",
        "checkout.addr_line2": "पता पंक्ति 2",
        "checkout.landmark": "पहचान चिह्न",
        "checkout.city": "शहर",
        "checkout.state": "राज्य",
        "checkout.pincode": "पिन कोड",
        "checkout.save_addr": "पता सहेजें",
        "checkout.step_payment": "2. भुगतान का तरीका",
        "checkout.rzp_title": "ऑनलाइन भुगतान (Razorpay)",
        "checkout.rzp_desc": "UPI, कार्ड, नेटबैंकिंग और वॉलेट (बैकएंड द्वारा सुरक्षित सत्यापित)",
        "checkout.cod_title": "कैश ऑन डिलीवरी (COD)",
        "checkout.cod_desc": "ऑर्डर मिलने पर नकद या UPI से भुगतान करें",
        "checkout.online_disabled_msg": "ऑनलाइन भुगतान अस्थायी रूप से अनुपलब्ध है। कृपया कैश ऑन डिलीवरी चुनें।",
        "checkout.delivery_notes": "डिलीवरी निर्देश (वैकल्पिक)",
        "checkout.notes_placeholder": "पहुंचने से पहले कॉल करें...",
        "checkout.order_summary": "ऑर्डर सारांश",
        "checkout.total_mrp": "कुल MRP",
        "checkout.savings": "बचत",
        "checkout.cart_subtotal": "कार्ट उप-योग",
        "checkout.shipping_charge": "डिलीवरी शुल्क",
        "checkout.not_applicable": "लागू नहीं",
        "checkout.final_payable": "कुल देय राशि",
        "checkout.min_order_title": "न्यूनतम ऑर्डर राशि {amount} है।",
        "checkout.min_order_add_confirm": "अपना ऑर्डर कन्फर्म करने के लिए {remaining} और जोड़ें।",
        "checkout.place_order": "ऑर्डर कन्फर्म करें",
        "checkout.stock_unavailable": "मांगी गई मात्रा फिलहाल स्टॉक में उपलब्ध नहीं है।",
        # Orders History
        "orders.title": "मेरे ऑर्डर — Apna Market",
        "orders.heading": "मेरे ऑर्डर का इतिहास",
        "orders.order_prefix": "ऑर्डर #",
        "orders.placed_on": "ऑर्डर दिनांक:",
        "orders.method": "माध्यम:",
        "orders.payment": "भुगतान:",
        "orders.products_ordered": "ऑर्डर किए गए उत्पाद",
        "orders.item_singular": "उत्पाद",
        "orders.item_plural": "उत्पाद",
        "orders.qty": "मात्रा:",
        "orders.item_total": "उत्पाद कुल",
        "orders.no_items": "इस ऑर्डर के लिए कोई उत्पाद विवरण नहीं मिला।",
        "orders.subtotal_label": "उप-योग:",
        "orders.shipping_label": "डिलीवरी शुल्क:",
        "orders.total_label": "कुल राशि:",
        "orders.otp_heading": "डिलीवरी पुष्टि OTP",
        "orders.otp_sent_to": "({mobile} पर भेजा गया):",
        "orders.otp_share_before": "यह पिन हमारे डिलीवरी पार्टनर को ",
        "orders.otp_share_strong": "ऑर्डर मिलने के बाद ही दें",
        "orders.otp_waiting": "जब स्टोर आपका ऑर्डर ",
        "orders.otp_waiting_or": " चिह्नित करेगा (या डिलीवरी OTP भेजेगा), तो यह यहाँ दिखेगा।",
        "orders.otp_verified_prefix": "मोबाइल OTP से डिलीवरी की पुष्टि:",
        "orders.deliver_to": "डिलीवरी पता:",
        "orders.cancel_order": "ऑर्डर रद्द करें",
        "orders.empty_title": "अभी तक कोई ऑर्डर नहीं",
        "orders.empty_desc": "हमारा स्टोर देखें और अपना पहला ऑर्डर दें!",
        "orders.start_shopping": "खरीदारी शुरू करें",
        "orders.method_cod": "COD",
        "orders.method_razorpay": "RAZORPAY",
        # Statuses
        "status.pending": "लंबित",
        "status.confirmed": "कन्फर्म",
        "status.processing": "तैयार हो रहा है",
        "status.shipped": "भेजा गया",
        "status.delivered": "डिलीवर हुआ",
        "status.cancelled": "रद्द",
        "payment_status.pending": "लंबित",
        "payment_status.cod_pending": "COD लंबित",
        "payment_status.created": "प्रारंभिक",
        "payment_status.paid": "भुगतान पूर्ण",
        "payment_status.failed": "असफल",
        "payment_status.refunded": "वापसी पूर्ण",
        # Wishlist
        "wishlist.title": "मेरी इच्छा-सूची — Apna Market",
        "wishlist.heading": "मेरी इच्छा-सूची",
        "wishlist.move_to_cart": "कार्ट में ले जाएं",
        "wishlist.out_of_stock": "स्टॉक समाप्त",
        "wishlist.remove": "हटाएं",
        "wishlist.empty_title": "आपकी इच्छा-सूची खाली है",
        "wishlist.empty_desc": "बाद के लिए सहेजने हेतु किसी भी उत्पाद पर दिल के आइकन पर टैप करें।",
        "wishlist.explore_categories": "श्रेणियाँ देखें",
        # Profile
        "profile.title": "मेरी प्रोफ़ाइल — Apna Market",
        "profile.heading": "मेरी प्रोफ़ाइल और पते",
        "profile.personal_info": "व्यक्तिगत जानकारी",
        "profile.email_verified": "ईमेल सत्यापित",
        "profile.verify_email_cta": "ईमेल OTP सत्यापित करें →",
        "profile.full_name": "पूरा नाम",
        "profile.email": "ईमेल",
        "profile.mobile": "मोबाइल नंबर",
        "profile.save_changes": "बदलाव सहेजें",
        "profile.change_password": "पासवर्ड बदलें",
        "profile.current_password": "वर्तमान पासवर्ड",
        "profile.new_password": "नया पासवर्ड",
        "profile.confirm_new_password": "नया पासवर्ड कन्फर्म करें",
        "profile.update_password": "पासवर्ड अपडेट करें",
        "profile.delivery_addresses": "डिलीवरी पते",
        "profile.default_badge": "मुख्य",
        "profile.delete": "हटाएं",
        "profile.no_addresses": "अभी कोई पता सहेजा नहीं गया है।",
        "profile.add_new_address": "नया पता जोड़ें",
        "profile.recipient_name": "प्राप्तकर्ता का नाम",
        "profile.mobile_short": "मोबाइल",
        "profile.addr_line1": "पता पंक्ति 1",
        "profile.city": "शहर",
        "profile.state": "राज्य",
        "profile.pincode": "पिन कोड",
        "profile.type": "प्रकार",
        "profile.type_home": "घर",
        "profile.type_work": "कार्यालय",
        "profile.type_other": "अन्य",
        "profile.add_address": "पता जोड़ें",
        "profile.view_orders": "मेरे ऑर्डर देखें →",
        "profile.logout": "लॉगआउट",
        # Auth Pages
        "auth.login_title": "ग्राहक लॉगिन — Apna Market",
        "auth.login_heading": "वापस स्वागत है",
        "auth.login_subtitle": "अपने Apna Market ग्राहक खाते में साइन इन करें।",
        "auth.email_label": "ईमेल पता",
        "auth.email_placeholder": "you@example.com",
        "auth.password_label": "पासवर्ड",
        "auth.password_placeholder": "पासवर्ड दर्ज करें",
        "auth.login_btn": "लॉगिन",
        "auth.forgot_password_link": "पासवर्ड भूल गए?",
        "auth.verify_otp_link": "ईमेल OTP सत्यापित करें",
        "auth.new_here": "Apna Market पर नए हैं?",
        "auth.create_account_link": "नया खाता बनाएं",
        "auth.register_title": "खाता बनाएं — Apna Market",
        "auth.register_heading": "ग्राहक खाता बनाएं",
        "auth.register_subtitle": "किराना, हार्डवेयर और उपहार खरीदने के लिए पंजीकरण करें।",
        "auth.full_name": "पूरा नाम",
        "auth.name_placeholder": "Aarav Sharma",
        "auth.mobile_label": "मोबाइल नंबर",
        "auth.password_rules": "पासवर्ड (कम से कम 8 अक्षर, अक्षर + अंक)",
        "auth.confirm_password": "पासवर्ड कन्फर्म करें",
        "auth.register_btn": "रजिस्टर करें और ईमेल OTP भेजें",
        "auth.already_registered": "पहले से पंजीकृत हैं?",
        "auth.login_link": "लॉगिन करें",
        "auth.verify_title": "ईमेल OTP सत्यापन — Apna Market",
        "auth.verify_heading": "अपना ईमेल सत्यापित करें",
        "auth.verify_subtitle": "अपने पंजीकृत ईमेल पते पर भेजा गया 6-अंकीय OTP दर्ज करें।",
        "auth.otp_label": "6-अंकीय OTP",
        "auth.verify_btn": "ईमेल सत्यापित करें",
        "auth.resend_btn": "OTP पुनः भेजें",
        "auth.forgot_title": "पासवर्ड रीसेट — Apna Market",
        "auth.forgot_heading": "पासवर्ड भूल गए / रीसेट करें",
        "auth.forgot_subtitle": "ईमेल द्वारा OTP प्राप्त करें और नया पासवर्ड सेट करें।",
        "auth.registered_email": "पंजीकृत ईमेल",
        "auth.send_reset_otp": "पासवर्ड रीसेट OTP भेजें",
        "auth.new_password": "नया पासवर्ड",
        "auth.confirm_new_password": "नया पासवर्ड कन्फर्म करें",
        "auth.reset_btn": "पासवर्ड रीसेट करें",
        # Client JS runtime messages
        "js.request_failed": "अनुरोध असफल रहा",
        "js.added_to_cart": "कार्ट में जोड़ा गया!",
        "js.login_to_add_cart": "कार्ट में उत्पाद जोड़ने के लिए कृपया लॉगिन करें।",
        "js.removed_from_wishlist": "इच्छा-सूची से हटाया गया।",
        "js.saved_to_wishlist": "इच्छा-सूची में सहेजा गया!",
        "js.login_to_save_wishlist": "इच्छा-सूची में सहेजने के लिए कृपया लॉगिन करें।",
        "js.select_address": "कृपया डिलीवरी पता चुनें या नया पता जोड़ें।",
        "js.rzp_load_failed": "Razorpay चेकआउट लोड नहीं हो सका।",
        "js.payment_verify_failed": "भुगतान सत्यापन असफल रहा: ",
        "js.payment_failed": "भुगतान असफल रहा। कृपया पुनः प्रयास करें।",
        "js.confirm_cancel_order": "क्या आप वाकई यह ऑर्डर रद्द करना चाहते हैं?",
        "js.enter_email_first": "पहले अपना ईमेल दर्ज करें।",
        "js.redirecting_login": "लॉगिन पृष्ठ पर ले जाया जा रहा है...",
        "js.profile_updated": "प्रोफ़ाइल सफलतापूर्वक अपडेट हो गई।",
        "js.password_updated": "पासवर्ड सफलतापूर्वक अपडेट हो गया।",
        "js.lang_change_failed": "अभी भाषा बदलना संभव नहीं है।",
    },
    "mr": {
        # Navbar & Footer
        "nav.language": "भाषा",
        "nav.search_placeholder": "किराणा, हार्डवेअर, भेटवस्तू शोधा...",
        "nav.search_label": "उत्पादने शोधा",
        "nav.search_btn": "शोधा",
        "nav.wishlist": "विशलिस्ट",
        "nav.cart": "शॉपिंग कार्ट",
        "nav.cart_short": "कार्ट",
        "nav.profile": "ग्राहक प्रोफाइल",
        "nav.my_profile": "माझी प्रोफाइल",
        "nav.my_orders": "माझ्या ऑर्डर",
        "nav.saved_wishlist": "जतन केलेली विशलिस्ट",
        "nav.logout": "लॉगआउट",
        "nav.login": "लॉगिन",
        "nav.register": "नोंदणी करा",
        "nav.home": "होम",
        "nav.brand_tagline": "किराणा, हार्डवेअर आणि भेटवस्तूंसाठी तुमचे विश्वासू स्टोअर.",
        "nav.categories": "श्रेण्या",
        "nav.track_orders": "ऑर्डर ट्रॅक करा",
        # Home
        "home.title": "Apna Market — ताजा किराणा, हार्डवेअर आणि भेटवस्तू",
        "home.promotional_offers": "विशेष ऑफर्स",
        "home.banner_badge": "APNA MARKET मध्ये स्वागत आहे",
        "home.banner_title": "दैनंदिन किराणा, हार्डवेअर आणि भेटवस्तू",
        "home.banner_subtitle": "ताजी उत्पादने, प्रमाणित गुणवत्ता, जलद डिलिव्हरी आणि Razorpay / COD सोय.",
        "home.banner_alt": "Apna Market ऑफर्स",
        "home.shop_by_category_cta": "श्रेणीनुसार खरेदी करा →",
        "home.shop_deals": "ऑफर्स पहा →",
        "home.prev_banner": "मागील बॅनर",
        "home.next_banner": "पुढील बॅनर",
        "home.shop_by_category": "श्रेणीनुसार खरेदी करा",
        "home.pick_category": "उत्पादने पाहण्यासाठी श्रेणी निवडा",
        "home.item_singular": "वस्तू",
        "home.item_plural": "वस्तू",
        "home.coming_soon": "कॅटलॉग लवकरच येत आहे",
        "home.coming_soon_desc": "स्टोअर प्रशासकाने जोडलेल्या श्रेण्या येथे दिसतील.",
        # Catalog
        "catalog.products_title": "उत्पादने",
        "catalog.products_found": "{total} उत्पादने आढळली",
        "catalog.save_wishlist": "विशलिस्टमध्ये जतन करा",
        "catalog.save_wishlist_aria": "{name} विशलिस्टमध्ये जतन करा",
        "catalog.add_to_cart": "कार्टमध्ये जोडा",
        "catalog.out_of_stock": "स्टॉक संपला",
        "catalog.details": "तपशील",
        "catalog.place_order": "ऑर्डर करा",
        "catalog.off_badge": "{pct}% सूट",
        "catalog.no_products": "जुळणारी उत्पादने सापडली नाहीत",
        "catalog.no_products_desc": "कृपया शोध शब्द बदला किंवा दुसरी श्रेणी पहा.",
        "catalog.browse_categories": "श्रेण्या पहा",
        "catalog.search_prefix": "शोध",
        # Product Detail
        "product.sku": "SKU",
        "product.save_pct": "{pct}% बचत",
        "product.in_stock_many": "स्टॉकमध्ये उपलब्ध ({count} उपलब्ध)",
        "product.hurry_left": "त्वरा करा! फक्त {count} शिल्लक",
        "product.out_of_stock": "स्टॉक संपला",
        "product.default_desc": "Apna Market कडील गुणवत्ता-तपासलेले उत्पादन.",
        "product.qty": "प्रमाण:",
        "product.add_to_cart": "कार्टमध्ये जोडा",
        "product.place_order": "ऑर्डर करा",
        "product.unavailable": "सध्या अनुपलब्ध",
        "product.save_wishlist": "♥ विशलिस्टमध्ये जतन करा",
        "product.related_in": "{category} मधील संबंधित उत्पादने",
        # Cart
        "cart.title": "शॉपिंग कार्ट",
        "cart.stock_limit_msg": "स्टॉकमध्ये फक्त {count} उपलब्ध आहेत. कृपया प्रमाण कमी करा.",
        "cart.remove": "काढा",
        "cart.order_summary": "ऑर्डर सारांश",
        "cart.total_mrp": "एकूण MRP",
        "cart.product_discount": "उत्पादन सूट",
        "cart.cart_subtotal": "कार्ट उप-बेरीज",
        "cart.shipping_charge": "डिलिव्हरी शुल्क",
        "cart.not_applicable": "लागू नाही",
        "cart.final_payable": "अंतिम देय रक्कम",
        "cart.min_order_title": "किमान ऑर्डर रक्कम {amount} आहे.",
        "cart.min_order_add_place": "तुमची ऑर्डर निश्चित करण्यासाठी आणखी {remaining} जोडा.",
        "cart.proceed_checkout": "चेकआउटवर जा",
        "cart.proceed_checkout_arrow": "चेकआउटवर जा →",
        "cart.stock_issue_checkout": "काही वस्तू उपलब्ध स्टॉकपेक्षा जास्त आहेत. कृपया प्रमाण बदला.",
        "cart.empty_title": "तुमचे कार्ट रिकामे आहे",
        "cart.empty_desc": "खरेदी सुरू करण्यासाठी किराणा, हार्डवेअर किंवा भेटवस्तू जोडा.",
        "cart.continue_shopping": "खरेदी सुरू ठेवा",
        # Checkout
        "checkout.title": "चेकआउट — Apna Market",
        "checkout.heading": "सुरक्षित चेकआउट",
        "checkout.empty_title": "तुमचे कार्ट रिकामे आहे",
        "checkout.shop_now": "आता खरेदी करा",
        "checkout.step_address": "1. डिलिव्हरी पत्ता निवडा",
        "checkout.add_new_address": "+ नवीन पत्ता जोडा",
        "checkout.no_saved_addr": "अद्याप कोणताही पत्ता जतन केलेला नाही. खाली नवीन पत्ता जोडा.",
        "checkout.add_addr_heading": "डिलिव्हरी पत्ता जोडा",
        "checkout.full_name": "पूर्ण नाव",
        "checkout.mobile": "मोबाईल नंबर",
        "checkout.addr_line1": "पत्ता ओळ 1",
        "checkout.addr_line2": "पत्ता ओळ 2",
        "checkout.landmark": "जवळची खूण",
        "checkout.city": "शहर",
        "checkout.state": "राज्य",
        "checkout.pincode": "पिन कोड",
        "checkout.save_addr": "पत्ता जतन करा",
        "checkout.step_payment": "2. पेमेंट पद्धत",
        "checkout.rzp_title": "ऑनलाइन पेमेंट (Razorpay)",
        "checkout.rzp_desc": "UPI, कार्ड, नेटबँकिंग आणि वॉलेट (बॅकएंडवर सुरक्षित तपासणी)",
        "checkout.cod_title": "कॅश ऑन डिलिव्हरी (COD)",
        "checkout.cod_desc": "ऑर्डर मिळाल्यावर रोख किंवा UPI ने पैसे द्या",
        "checkout.online_disabled_msg": "ऑनलाइन पेमेंट तात्पुरते उपलब्ध नाही. कृपया कॅश ऑन डिलिव्हरी निवडा.",
        "checkout.delivery_notes": "डिलिव्हरी सूचना (ऐच्छिक)",
        "checkout.notes_placeholder": "येण्यापूर्वी कॉल करा...",
        "checkout.order_summary": "ऑर्डर सारांश",
        "checkout.total_mrp": "एकूण MRP",
        "checkout.savings": "बचत",
        "checkout.cart_subtotal": "कार्ट उप-बेरीज",
        "checkout.shipping_charge": "डिलिव्हरी शुल्क",
        "checkout.not_applicable": "लागू नाही",
        "checkout.final_payable": "अंतिम देय रक्कम",
        "checkout.min_order_title": "किमान ऑर्डर रक्कम {amount} आहे.",
        "checkout.min_order_add_confirm": "तुमची ऑर्डर निश्चित करण्यासाठी आणखी {remaining} जोडा.",
        "checkout.place_order": "ऑर्डर निश्चित करा",
        "checkout.stock_unavailable": "मागितलेले प्रमाण सध्या स्टॉकमध्ये उपलब्ध नाही.",
        # Orders History
        "orders.title": "माझ्या ऑर्डर — Apna Market",
        "orders.heading": "माझ्या ऑर्डरचा इतिहास",
        "orders.order_prefix": "ऑर्डर #",
        "orders.placed_on": "ऑर्डर दिनांक:",
        "orders.method": "पद्धत:",
        "orders.payment": "पेमेंट:",
        "orders.products_ordered": "ऑर्डर केलेली उत्पादने",
        "orders.item_singular": "वस्तू",
        "orders.item_plural": "वस्तू",
        "orders.qty": "प्रमाण:",
        "orders.item_total": "वस्तू एकूण",
        "orders.no_items": "या ऑर्डरसाठी कोणतीही उत्पादने नोंदवलेली नाहीत.",
        "orders.subtotal_label": "उप-बेरीज:",
        "orders.shipping_label": "डिलिव्हरी शुल्क:",
        "orders.total_label": "एकूण:",
        "orders.otp_heading": "डिलिव्हरी पुष्टी OTP",
        "orders.otp_sent_to": "({mobile} वर पाठवला):",
        "orders.otp_share_before": "हा पिन आमच्या डिलिव्हरी पार्टनरला ",
        "orders.otp_share_strong": "तुमची ऑर्डर मिळाल्यानंतरच द्या",
        "orders.otp_waiting": "स्टोअरने तुमची ऑर्डर ",
        "orders.otp_waiting_or": " केल्यावर (किंवा डिलिव्हरी OTP पाठवल्यावर) हा कोड येथे दिसेल.",
        "orders.otp_verified_prefix": "मोबाईल OTP द्वारे डिलिव्हरी निश्चित:",
        "orders.deliver_to": "डिलिव्हरी पत्ता:",
        "orders.cancel_order": "ऑर्डर रद्द करा",
        "orders.empty_title": "अद्याप कोणतीही ऑर्डर नाही",
        "orders.empty_desc": "आमचे स्टोअर पहा आणि तुमची पहिली ऑर्डर द्या!",
        "orders.start_shopping": "खरेदी सुरू करा",
        "orders.method_cod": "COD",
        "orders.method_razorpay": "RAZORPAY",
        # Statuses
        "status.pending": "प्रलंबित",
        "status.confirmed": "निश्चित",
        "status.processing": "तयार होत आहे",
        "status.shipped": "पाठवले",
        "status.delivered": "पोहोचले",
        "status.cancelled": "रद्द",
        "payment_status.pending": "प्रलंबित",
        "payment_status.cod_pending": "COD प्रलंबित",
        "payment_status.created": "सुरू केले",
        "payment_status.paid": "पूर्ण झाले",
        "payment_status.failed": "अयशस्वी",
        "payment_status.refunded": "परतावा पूर्ण",
        # Wishlist
        "wishlist.title": "माझी विशलिस्ट — Apna Market",
        "wishlist.heading": "माझी विशलिस्ट",
        "wishlist.move_to_cart": "कार्टमध्ये हलवा",
        "wishlist.out_of_stock": "स्टॉक संपला",
        "wishlist.remove": "काढा",
        "wishlist.empty_title": "तुमची विशलिस्ट रिकामी आहे",
        "wishlist.empty_desc": "नंतरसाठी जतन करण्यासाठी कोणत्याही उत्पादनावरील हृदयाच्या आयकॉनवर टॅप करा.",
        "wishlist.explore_categories": "श्रेण्या पहा",
        # Profile
        "profile.title": "माझी प्रोफाइल — Apna Market",
        "profile.heading": "माझी प्रोफाइल आणि पत्ते",
        "profile.personal_info": "वैयक्तिक माहिती",
        "profile.email_verified": "ईमेल सत्यापित",
        "profile.verify_email_cta": "ईमेल OTP सत्यापित करा →",
        "profile.full_name": "पूर्ण नाव",
        "profile.email": "ईमेल",
        "profile.mobile": "मोबाईल नंबर",
        "profile.save_changes": "बदल जतन करा",
        "profile.change_password": "पासवर्ड बदला",
        "profile.current_password": "सध्याचा पासवर्ड",
        "profile.new_password": "नवीन पासवर्ड",
        "profile.confirm_new_password": "नवीन पासवर्ड निश्चित करा",
        "profile.update_password": "पासवर्ड अपडेट करा",
        "profile.delivery_addresses": "डिलिव्हरी पत्ते",
        "profile.default_badge": "मुख्य",
        "profile.delete": "काढा",
        "profile.no_addresses": "अद्याप कोणतेही पत्ते जतन केलेले नाहीत.",
        "profile.add_new_address": "नवीन पत्ता जोडा",
        "profile.recipient_name": "प्राप्तकर्त्याचे नाव",
        "profile.mobile_short": "मोबाईल",
        "profile.addr_line1": "पत्ता ओळ 1",
        "profile.city": "शहर",
        "profile.state": "राज्य",
        "profile.pincode": "पिन कोड",
        "profile.type": "प्रकार",
        "profile.type_home": "घर",
        "profile.type_work": "कार्यालय",
        "profile.type_other": "इतर",
        "profile.add_address": "पत्ता जोडा",
        "profile.view_orders": "माझ्या ऑर्डर पहा →",
        "profile.logout": "लॉगआउट",
        # Auth Pages
        "auth.login_title": "ग्राहक लॉगिन — Apna Market",
        "auth.login_heading": "पुन्हा स्वागत आहे",
        "auth.login_subtitle": "तुमच्या Apna Market ग्राहक खात्यात साइन इन करा.",
        "auth.email_label": "ईमेल पत्ता",
        "auth.email_placeholder": "you@example.com",
        "auth.password_label": "पासवर्ड",
        "auth.password_placeholder": "पासवर्ड प्रविष्ट करा",
        "auth.login_btn": "लॉगिन",
        "auth.forgot_password_link": "पासवर्ड विसरलात?",
        "auth.verify_otp_link": "ईमेल OTP सत्यापित करा",
        "auth.new_here": "Apna Market वर नवीन आहात?",
        "auth.create_account_link": "नवीन खाते तयार करा",
        "auth.register_title": "खाते तयार करा — Apna Market",
        "auth.register_heading": "ग्राहक खाते तयार करा",
        "auth.register_subtitle": "किराणा, हार्डवेअर आणि भेटवस्तू खरेदीसाठी नोंदणी करा.",
        "auth.full_name": "पूर्ण नाव",
        "auth.name_placeholder": "Aarav Sharma",
        "auth.mobile_label": "मोबाईल नंबर",
        "auth.password_rules": "पासवर्ड (किमान 8 अक्षरे, अक्षरे + अंक)",
        "auth.confirm_password": "पासवर्ड निश्चित करा",
        "auth.register_btn": "नोंदणी करा आणि ईमेल OTP पाठवा",
        "auth.already_registered": "आधीच नोंदणी केली आहे?",
        "auth.login_link": "लॉगिन करा",
        "auth.verify_title": "ईमेल OTP पडताळणी — Apna Market",
        "auth.verify_heading": "तुमचा ईमेल सत्यापित करा",
        "auth.verify_subtitle": "तुमच्या नोंदणीकृत ईमेलवर पाठवलेला 6-अंकी OTP प्रविष्ट करा.",
        "auth.otp_label": "6-अंकी OTP",
        "auth.verify_btn": "ईमेल सत्यापित करा",
        "auth.resend_btn": "OTP पुन्हा पाठवा",
        "auth.forgot_title": "पासवर्ड रीसेट — Apna Market",
        "auth.forgot_heading": "पासवर्ड विसरलात / रीसेट करा",
        "auth.forgot_subtitle": "ईमेलवर OTP मागवा आणि नवीन पासवर्ड सेट करा.",
        "auth.registered_email": "नोंदणीकृत ईमेल",
        "auth.send_reset_otp": "पासवर्ड रीसेट OTP पाठवा",
        "auth.new_password": "नवीन पासवर्ड",
        "auth.confirm_new_password": "नवीन पासवर्ड निश्चित करा",
        "auth.reset_btn": "पासवर्ड रीसेट करा",
        # Client JS runtime messages
        "js.request_failed": "विनंती अयशस्वी झाली",
        "js.added_to_cart": "कार्टमध्ये जोडले!",
        "js.login_to_add_cart": "कार्टमध्ये वस्तू जोडण्यासाठी कृपया लॉगिन करा.",
        "js.removed_from_wishlist": "विशलिस्ट मधून काढले.",
        "js.saved_to_wishlist": "विशलिस्टमध्ये जतन केले!",
        "js.login_to_save_wishlist": "विशलिस्टमध्ये जतन करण्यासाठी कृपया लॉगिन करा.",
        "js.select_address": "कृपया डिलिव्हरी पत्ता निवडा किंवा नवीन पत्ता जोडा.",
        "js.rzp_load_failed": "Razorpay चेकआउट लोड होऊ शकले नाही.",
        "js.payment_verify_failed": "पेमेंट पडताळणी अयशस्वी: ",
        "js.payment_failed": "पेमेंट अयशस्वी झाले. कृपया पुन्हा प्रयत्न करा.",
        "js.confirm_cancel_order": "तुम्हाला ही ऑर्डर नक्की रद्द करायची आहे का?",
        "js.enter_email_first": "कृपया आधी तुमचा ईमेल प्रविष्ट करा.",
        "js.redirecting_login": "लॉगिन पृष्ठावर नेत आहे...",
        "js.profile_updated": "प्रोफाइल यशस्वीरित्या अपडेट झाली.",
        "js.password_updated": "पासवर्ड यशस्वीरित्या अपडेट झाला.",
        "js.lang_change_failed": "सध्या भाषा बदलता येत नाही.",
    },
}


_BACKEND_EXACT_MESSAGES: dict[str, dict[str, str]] = {
    "Online payment is temporarily unavailable. Please choose Cash on Delivery.": {
        "hi": "ऑनलाइन भुगतान अस्थायी रूप से अनुपलब्ध है। कृपया कैश ऑन डिलीवरी चुनें।",
        "mr": "ऑनलाइन पेमेंट तात्पुरते उपलब्ध नाही. कृपया कॅश ऑन डिलिव्हरी निवडा.",
    },
    "Your shopping cart is empty.": {
        "hi": "आपका शॉपिंग कार्ट खाली है।",
        "mr": "तुमचे शॉपिंग कार्ट रिकामे आहे.",
    },
    "Some items exceed available stock or are unavailable.": {
        "hi": "कुछ उत्पाद उपलब्ध स्टॉक से अधिक हैं या उपलब्ध नहीं हैं।",
        "mr": "काही उत्पादने उपलब्ध स्टॉकपेक्षा जास्त आहेत किंवा अनुपलब्ध आहेत.",
    },
    "Selected delivery address not found.": {
        "hi": "चयनित डिलीवरी पता नहीं मिला।",
        "mr": "निवडलेला डिलिव्हरी पत्ता सापडला नाही.",
    },
    "Cart item not found.": {
        "hi": "कार्ट आइटम नहीं मिला।",
        "mr": "कार्टमधील वस्तू सापडली नाही.",
    },
    "Product not found or currently unavailable.": {
        "hi": "उत्पाद नहीं मिला या फिलहाल अनुपलब्ध है।",
        "mr": "उत्पादन सापडले नाही किंवा सध्या अनुपलब्ध आहे.",
    },
    "Product not found.": {
        "hi": "उत्पाद नहीं मिला।",
        "mr": "उत्पादन सापडले नाही.",
    },
    "Category not found.": {
        "hi": "श्रेणी नहीं मिली।",
        "mr": "श्रेणी सापडली नाही.",
    },
    "Order not found.": {
        "hi": "ऑर्डर नहीं मिला।",
        "mr": "ऑर्डर सापडली नाही.",
    },
    "Address not found.": {
        "hi": "पता नहीं मिला।",
        "mr": "पत्ता सापडला नाही.",
    },
    "Customer account not found.": {
        "hi": "ग्राहक खाता नहीं मिला।",
        "mr": "ग्राहक खाते सापडले नाही.",
    },
    "Item not found in wishlist.": {
        "hi": "इच्छा-सूची में उत्पाद नहीं मिला।",
        "mr": "विशलिस्टमध्ये वस्तू सापडली नाही.",
    },
    "Invalid email or password.": {
        "hi": "अमान्य ईमेल या पासवर्ड।",
        "mr": "अवैध ईमेल किंवा पासवर्ड.",
    },
    "Your account has been deactivated. Contact support.": {
        "hi": "आपका खाता निष्क्रिय कर दिया गया है। सहायता से संपर्क करें।",
        "mr": "तुमचे खाते निष्क्रिय केले गेले आहे. कृपया मदतीसाठी संपर्क साधा.",
    },
    "An account with this email already exists.": {
        "hi": "इस ईमेल के साथ पहले से एक खाता मौजूद है।",
        "mr": "या ईमेलसह आधीपासूनच खाते अस्तित्वात आहे.",
    },
    "An account with this mobile number already exists.": {
        "hi": "इस मोबाइल नंबर के साथ पहले से एक खाता मौजूद है।",
        "mr": "या मोबाईल नंबरसह आधीपासूनच खाते अस्तित्वात आहे.",
    },
    "Invalid or expired OTP.": {
        "hi": "अमान्य या समय-सीमा समाप्त OTP।",
        "mr": "अवैध किंवा कालबाह्य OTP.",
    },
    "OTP has expired. Please request a new one.": {
        "hi": "OTP की समय-सीमा समाप्त हो गई है। कृपया नया OTP अनुरोध करें।",
        "mr": "OTP कालबाह्य झाला आहे. कृपया नवीन OTP मागवा.",
    },
    "Maximum OTP attempts exceeded. Please request a new OTP.": {
        "hi": "अधिकतम OTP प्रयास पूरे हो गए। कृपया नया OTP अनुरोध करें।",
        "mr": "OTP चे कमाल प्रयत्न पूर्ण झाले. कृपया नवीन OTP मागवा.",
    },
    "Invalid OTP code.": {
        "hi": "अमान्य OTP कोड।",
        "mr": "अवैध OTP कोड.",
    },
    "Unsupported OTP purpose.": {
        "hi": "असमर्थित OTP उद्देश्य।",
        "mr": "असमर्थित OTP हेतू.",
    },
    "Current password is incorrect.": {
        "hi": "वर्तमान पासवर्ड गलत है।",
        "mr": "सध्याचा पासवर्ड चुकीचा आहे.",
    },
    "This mobile number is already linked to another account.": {
        "hi": "यह मोबाइल नंबर पहले से किसी अन्य खाते से जुड़ा है।",
        "mr": "हा मोबाईल नंबर आधीपासूनच दुसऱ्या खात्याशी जोडलेला आहे.",
    },
    "Authentication required. Please log in as a customer.": {
        "hi": "प्रमाणीकरण आवश्यक है। कृपया ग्राहक के रूप में लॉगिन करें।",
        "mr": "लॉगिन आवश्यक आहे. कृपया ग्राहक म्हणून लॉगिन करा.",
    },
    "Invalid or missing CSRF token.": {
        "hi": "अमान्य या अनुपस्थित CSRF टोकन।",
        "mr": "अवैध किंवा गहाळ CSRF टोकन.",
    },
    "Invalid webhook signature.": {
        "hi": "अमान्य वेबहुक हस्ताक्षर।",
        "mr": "अवैध वेबहुक स्वाक्षरी.",
    },
    "Payment order reference mismatch.": {
        "hi": "भुगतान ऑर्डर संदर्भ मेल नहीं खाता।",
        "mr": "पेमेंट ऑर्डर संदर्भ जुळत नाही.",
    },
    "Razorpay payment signature verification failed.": {
        "hi": "Razorpay भुगतान हस्ताक्षर सत्यापन विफल रहा।",
        "mr": "Razorpay पेमेंट स्वाक्षरी पडताळणी अयशस्वी झाली.",
    },
    "Duplicate payment transaction ID detected.": {
        "hi": "डुप्लिकेट भुगतान लेनदेन ID का पता चला।",
        "mr": "डुप्लिकेट पेमेंट व्यवहार ID आढळला.",
    },
    "Razorpay test credentials are not configured in environment variables.": {
        "hi": "Razorpay क्रेडेंशियल कॉन्फ़िगर नहीं हैं।",
        "mr": "Razorpay क्रेडेन्शियल्स कॉन्फिगर केलेले नाहीत.",
    },
    "Use /api/payments/razorpay/create-order for online payments.": {
        "hi": "ऑनलाइन भुगतान के लिए ऑनलाइन भुगतान विकल्प का उपयोग करें।",
        "mr": "ऑनलाइन पेमेंटसाठी ऑनलाइन पेमेंट पर्याय वापरा.",
    },
    "Cart cleared.": {
        "hi": "कार्ट खाली कर दिया गया।",
        "mr": "कार्ट रिकामे केले गेले.",
    },
    "Logged out successfully.": {
        "hi": "सफलतापूर्वक लॉगआउट हो गया।",
        "mr": "यशस्वीरित्या लॉगआउट झाले.",
    },
    "Login successful.": {
        "hi": "लॉगिन सफल रहा।",
        "mr": "लॉगिन यशस्वी झाले.",
    },
    "Registration successful. Please verify your email using the OTP sent to your inbox.": {
        "hi": "पंजीकरण सफल रहा। कृपया अपने इनबॉक्स में भेजे गए OTP से अपना ईमेल सत्यापित करें।",
        "mr": "नोंदणी यशस्वी झाली. कृपया तुमच्या ईमेलवर पाठवलेल्या OTP ने ईमेल सत्यापित करा.",
    },
    "Email verified successfully.": {
        "hi": "ईमेल सफलतापूर्वक सत्यापित हो गया।",
        "mr": "ईमेल यशस्वीरित्या सत्यापित झाला.",
    },
    "If an account exists for that email, a new OTP has been sent.": {
        "hi": "यदि उस ईमेल से खाता जुड़ा है, तो एक नया OTP भेज दिया गया है।",
        "mr": "या ईमेलवर खाते असल्यास नवीन OTP पाठवला आहे.",
    },
    "If your email is registered, a password reset OTP has been sent.": {
        "hi": "यदि आपका ईमेल पंजीकृत है, तो पासवर्ड रीसेट OTP भेज दिया गया है।",
        "mr": "तुमचा ईमेल नोंदणीकृत असल्यास पासवर्ड रीसेट OTP पाठवला आहे.",
    },
    "Password reset successful. You can now log in.": {
        "hi": "पासवर्ड रीसेट सफल रहा। अब आप लॉगिन कर सकते हैं।",
        "mr": "पासवर्ड रीसेट यशस्वी झाले. तुम्ही आता लॉगिन करू शकता.",
    },
    "Password changed successfully.": {
        "hi": "पासवर्ड सफलतापूर्वक बदल दिया गया।",
        "mr": "पासवर्ड यशस्वीरित्या बदलला आहे.",
    },
    "Address deleted.": {
        "hi": "पता हटा दिया गया।",
        "mr": "पत्ता काढून टाकला आहे.",
    },
}


def normalize_language(lang: str | None) -> str:
    """Return validated supported language code, defaulting to English."""
    cleaned = (lang or "").strip().lower()
    if cleaned in SUPPORTED_LANGUAGES:
        return cleaned
    return DEFAULT_LANGUAGE


def get_request_language(request: Request) -> str:
    """Resolve active UI language from am_lang cookie or X-Language header."""
    header_lang = request.headers.get("x-language")
    if header_lang and header_lang.strip().lower() in SUPPORTED_LANGUAGES:
        return header_lang.strip().lower()
    return normalize_language(request.cookies.get(LANG_COOKIE_NAME))


def translate(key: str, lang: str = DEFAULT_LANGUAGE, **kwargs) -> str:
    """Lookup localized string cleanly without altering entity data or brand names."""
    code = normalize_language(lang)
    text = TRANSLATIONS.get(code, {}).get(key) or TRANSLATIONS[DEFAULT_LANGUAGE].get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


def build_client_i18n_bundle(lang: str = DEFAULT_LANGUAGE) -> dict[str, str]:
    """Return JS runtime translation dictionary cleanly serialized for client scripts."""
    code = normalize_language(lang)
    en_dict = TRANSLATIONS[DEFAULT_LANGUAGE]
    lang_dict = TRANSLATIONS.get(code, en_dict)
    return {
        k: lang_dict.get(k, v)
        for k, v in en_dict.items()
        if k.startswith("js.")
    }


def localize_api_message(message: str, lang: str = DEFAULT_LANGUAGE) -> str:
    """Translate known backend error/success messages while keeping product names untouched."""
    code = normalize_language(lang)
    if code == DEFAULT_LANGUAGE or not message:
        return message

    exact = _BACKEND_EXACT_MESSAGES.get(message, {}).get(code)
    if exact:
        return exact

    # Minimum order message with dynamic amount: preserve INR amount cleanly
    min_match = re.match(r"^Minimum order amount is (₹[\d,]+(?:\.\d{2})?)\.$", message)
    if min_match:
        amount = min_match.group(1)
        if code == "hi":
            return f"न्यूनतम ऑर्डर राशि {amount} है।"
        return f"किमान ऑर्डर रक्कम {amount} आहे."

    # Out of stock / stock count warnings preserving product name untranslated
    m_stock_named = re.match(r"^Only (\d+) unit\(s\) of '(.+)' available in stock\.$", message)
    if m_stock_named:
        cnt, name = m_stock_named.groups()
        if code == "hi":
            return f"'{name}' की केवल {cnt} इकाई स्टॉक में उपलब्ध है।"
        return f"'{name}' ची फक्त {cnt} संख्या स्टॉकमध्ये उपलब्ध आहे."

    m_stock = re.match(r"^Only (\d+) unit\(s\) available in stock\.$", message)
    if m_stock:
        cnt = m_stock.group(1)
        if code == "hi":
            return f"स्टॉक में केवल {cnt} इकाई उपलब्ध है।"
        return f"स्टॉकमध्ये फक्त {cnt} संख्या उपलब्ध आहे."

    m_oos = re.match(r"^'(.+)' is currently out of stock\.$", message)
    if m_oos:
        name = m_oos.group(1)
        if code == "hi":
            return f"'{name}' फिलहाल स्टॉक में नहीं है।"
        return f"'{name}' सध्या स्टॉकमध्ये उपलब्ध नाही."

    m_unavail = re.match(r"^Product '(.+)' is no longer available\.$", message)
    if m_unavail:
        name = m_unavail.group(1)
        if code == "hi":
            return f"उत्पाद '{name}' अब उपलब्ध नहीं है।"
        return f"उत्पादन '{name}' आता उपलब्ध नाही."

    m_insuff = re.match(r"^Insufficient stock for '(.+)'\.$", message)
    if m_insuff:
        name = m_insuff.group(1)
        if code == "hi":
            return f"'{name}' के लिए पर्याप्त स्टॉक उपलब्ध नहीं है।"
        return f"'{name}' साठी पुरेसा स्टॉक उपलब्ध नाही."

    m_cancel = re.match(r"^Order cannot be cancelled once status is '([a-z_]+)'\.$", message)
    if m_cancel:
        st_key = f"status.{m_cancel.group(1)}"
        localized_st = translate(st_key, code)
        if code == "hi":
            return f"ऑर्डर स्थिति '{localized_st}' होने के बाद इसे रद्द नहीं किया जा सकता।"
        return f"ऑर्डरची स्थिती '{localized_st}' झाल्यावर ती रद्द करता येत नाही."

    if "Too many requests" in message:
        if code == "hi":
            return "बहुत अधिक अनुरोध। कृपया कुछ समय बाद पुनः प्रयास करें।"
        return "खूप जास्त विनंत्या पाठवल्या आहेत. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा."

    return message


def localize_validation_error_msg(msg: str, lang: str = DEFAULT_LANGUAGE) -> str:
    """Localize common Pydantic validation error phrases for Hindi and Marathi."""
    code = normalize_language(lang)
    if code == DEFAULT_LANGUAGE or not msg:
        return msg

    cleaned = msg
    if cleaned.startswith("Value error, "):
        cleaned = cleaned[len("Value error, ") :]

    if "valid email address" in cleaned.lower():
        return (
            "कृपया मान्य ईमेल पता दर्ज करें।"
            if code == "hi"
            else "कृपया वैध ईमेल पत्ता प्रविष्ट करा."
        )
    if "Field required" in cleaned:
        return (
            "यह फ़ील्ड आवश्यक है।"
            if code == "hi"
            else "हे फील्ड आवश्यक आहे."
        )
    m_min_chars = re.search(r"at least (\d+) character", cleaned)
    if m_min_chars:
        n = m_min_chars.group(1)
        return (
            f"कम से कम {n} अक्षर आवश्यक हैं।"
            if code == "hi"
            else f"किमान {n} अक्षरे आवश्यक आहेत."
        )
    if "password" in cleaned.lower() and "match" in cleaned.lower():
        return (
            "पासवर्ड मेल नहीं खाते।"
            if code == "hi"
            else "पासवर्ड जुळत नाहीत."
        )
    return localize_api_message(cleaned, code)
