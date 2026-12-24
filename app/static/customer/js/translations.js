/* Apna Market - Centralized Client & Shared Translation System (EN / HI / MR) */
(function (global) {
  "use strict";

  const STORAGE_KEY = "apna_market_lang";
  const COOKIE_NAME = "am_lang";
  const DEFAULT_LANGUAGE = "en";
  const SUPPORTED_LANGUAGES = ["en", "hi", "mr"];

  const I18N_DATA = /* <I18N_JSON_START> */ {
    "ui": {
      "en": {
        "nav.primary_nav": "Primary Navigation",
        "nav.language": "Language",
        "nav.search_placeholder": "Search grocery, hardware, gift items...",
        "nav.search_label": "Search products",
        "nav.search_btn": "Search",
        "nav.wishlist": "Wishlist",
        "nav.cart": "Shopping Cart",
        "nav.cart_short": "Cart",
        "nav.profile": "My Account",
        "nav.my_profile": "My Profile",
        "nav.my_orders": "My Orders",
        "nav.saved_wishlist": "Saved Wishlist",
        "nav.customer_support": "Customer Support",
        "nav.logout": "Logout",
        "nav.login": "Login",
        "nav.register": "Register",
        "nav.home": "Home",
        "nav.brand_tagline": "Your trusted single-seller store for Grocery, Hardware & Gifts.",
        "nav.categories": "Categories",
        "nav.track_orders": "Track Orders",
        "nav.seller_portal": "Shopkeeper Portal",
        "nav.sell_on_apna": "Sell on Apna Market",
        "home.title": "Apna Market — Fresh Grocery, Hardware & Gifts",
        "home.promotional_offers": "Promotional Offers",
        "home.banner_badge": "WELCOME TO APNA MARKET",
        "home.banner_title": "Your Chitegaon Market Is Now Online",
        "home.banner_subtitle": "Order from Home",
        "home.banner_alt": "Apna Market Offers",
        "home.shop_by_category_cta": "Explore Offers →",
        "home.shop_deals": "Explore Offers →",
        "home.prev_banner": "Previous banner",
        "home.next_banner": "Next banner",
        "home.shop_by_category": "Shop by Category",
        "home.pick_category": "Pick a category to explore products",
        "home.item_singular": "item",
        "home.item_plural": "items",
        "home.coming_soon": "Storefront Catalog Coming Soon",
        "home.coming_soon_desc": "Categories added by the store administrator will appear here.",
        "catalog.products_title": "Products",
        "catalog.products_found": "{total} product(s) found",
        "catalog.save_wishlist": "Save to Wishlist",
        "catalog.save_wishlist_aria": "Save {name} to wishlist",
        "catalog.add_to_cart": "Add to Cart",
        "catalog.out_of_stock": "Out of Stock",
        "catalog.details": "Details",
        "catalog.place_order": "Buy Now",
        "catalog.off_badge": "{pct}% OFF",
        "catalog.no_products": "No matching products found",
        "catalog.no_products_desc": "Try adjusting your search keywords or browsing another category.",
        "catalog.browse_categories": "Browse Categories",
        "catalog.search_prefix": "Search",
        "product.details_heading": "Product Details",
        "product.sku": "SKU",
        "product.price_label": "Price:",
        "product.save_pct": "Save {pct}%",
        "product.in_stock_many": "In Stock ({count} available)",
        "product.hurry_left": "Hurry! Only {count} left",
        "product.out_of_stock": "Out of Stock",
        "product.default_desc": "Quality verified product from Apna Market.",
        "product.qty": "Qty:",
        "product.add_to_cart": "Add to Cart",
        "product.place_order": "Buy Now",
        "product.unavailable": "Currently Unavailable",
        "product.save_wishlist": "♥ Save to Wishlist",
        "product.related_in": "Related Products in {category}",
        "cart.title": "Shopping Cart",
        "cart.stock_limit_msg": "Only {count} in stock. Please reduce quantity.",
        "cart.update_hint": "Update Cart",
        "cart.remove": "Remove",
        "cart.order_summary": "Order Summary",
        "cart.total_mrp": "Total MRP",
        "cart.product_discount": "Product Discount",
        "cart.cart_subtotal": "Cart Subtotal",
        "cart.shipping_charge": "Shipping Charges",
        "cart.min_order_label": "Minimum Order Amount",
        "cart.not_applicable": "Not applicable",
        "cart.final_payable": "Final Payable",
        "cart.min_order_title": "Minimum order amount is {amount}.",
        "cart.min_order_add_place": "Add {remaining} more to confirm your order.",
        "cart.proceed_checkout": "Checkout",
        "cart.proceed_checkout_arrow": "Proceed to Checkout →",
        "cart.stock_issue_checkout": "Some items exceed available stock. Adjust quantities before checkout.",
        "cart.empty_title": "Your Shopping Cart is Empty",
        "cart.empty_desc": "Add fresh Grocery, Hardware, or Gift items to begin checkout.",
        "cart.continue_shopping": "Continue Shopping",
        "checkout.title": "Checkout — Apna Market",
        "checkout.heading": "Secure Checkout",
        "checkout.empty_title": "Your cart is empty",
        "checkout.shop_now": "Shop Now",
        "checkout.step_address": "1. Delivery Address",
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
        "checkout.order_summary": "Order Confirmation Summary",
        "checkout.total_mrp": "Total MRP",
        "checkout.savings": "Savings",
        "checkout.cart_subtotal": "Cart Subtotal",
        "checkout.shipping_charge": "Shipping Charges",
        "checkout.not_applicable": "Not applicable",
        "checkout.final_payable": "Final Payable",
        "checkout.min_order_title": "Minimum order amount is {amount}.",
        "checkout.min_order_add_confirm": "Add {remaining} more to confirm your order.",
        "checkout.place_order": "Place Order",
        "checkout.stock_unavailable": "Requested quantity is currently unavailable in stock.",
        "orders.title": "My Orders — Apna Market",
        "orders.heading": "My Order History",
        "orders.order_prefix": "Order #",
        "orders.placed_on": "Placed on",
        "orders.method": "Method:",
        "orders.payment": "Payment:",
        "orders.status_label": "Order Status:",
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
        "wishlist.title": "My Wishlist — Apna Market",
        "wishlist.heading": "My Wishlist",
        "wishlist.move_to_cart": "Move to Cart",
        "wishlist.out_of_stock": "Out of Stock",
        "wishlist.remove": "Remove",
        "wishlist.empty_title": "Your Wishlist is Empty",
        "wishlist.empty_desc": "Tap the heart icon on any product to save it for later.",
        "wishlist.explore_categories": "Explore Categories",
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
        "auth.customer_tab": "Customer",
        "auth.shopkeeper_tab": "Shopkeeper",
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
        "shops.shop_by_store": "Shop by Store",
        "shops.pick_store": "Explore verified local shops organized by category",
        "shops.visit_shop": "Visit Shop",
        "shops.sell_cta": "Become a Shopkeeper →",
        "shops.seller_login": "Shopkeeper Login",
        "shops.all_shops_filter": "All Approved Shops",
        "shops.filter_by_shop": "Filter products by shop",
        "shops.no_shops": "No Shops Available",
        "shops.no_shops_desc": "Active shops added by the store administrator will appear here.",
        "shops.default_desc": "Quality products and trusted local fulfillment.",
        "shops.category_shops_heading": "Shops in this Category",
        "shops.no_category_shops": "No active shops listed in this category yet.",
        "shops.search_shops": "Search shops...",
        "shops.search_btn": "Find Shops",
        "shops.clear_search": "Clear",
        "shops.shop_products": "Shop Products",
        "shops.search_in_shop": "Search products in this shop...",
        "shops.no_shop_products": "No products listed in this shop yet.",
        "shops.store_label": "Store",
        "shops.manage_shops": "Manage Shops",
        "shops.add_shop": "Add Shop",
        "shops.edit_shop": "Edit Shop",
        "shops.delete_shop": "Delete Shop",
        "shops.shop_name": "Shop Name",
        "shops.shop_description": "Shop Description",
        "shops.select_category": "Select Category",
        "shops.sort_newest": "Newest First",
        "shops.sort_price_asc": "Price: Low to High",
        "shops.sort_price_desc": "Price: High to Low",
        "shops.sort_name_asc": "Name: A to Z",
        "shops.more_shops": "More Shops →",
        "shops.all_shops_title": "All Shops — Apna Market",
        "shops.all_shops_heading": "All Approved Shops",
        "shops.all_shops_subtitle": "Browse trusted local stores across every category",
        "shops.shops_found": "{total} shop(s) available",
        "shops.all_categories": "All Categories",
        "shops.filter_by_category": "Filter by category",
        "shops.back_to_home": "← Back to Home",
        "shipping.conditions_heading": "Current Shipping Conditions",
        "shipping.settings": "Shipping Settings",
        "shipping.save_settings": "Save Shipping Settings",
        "shipping.reset_defaults": "Reset to Default Values",
        "shipping.order_not_allowed": "Order Not Allowed",
        "shipping.below_min": "Below {min}: Order Not Allowed",
        "shipping.tier_range": "{min} – {max}: {charge}",
        "shipping.tier_above": "Above {min}: {charge}",
        "sales.reset_data": "Reset Sales Data",
        "sales.reset_confirmation": "Reset Confirmation",
        "sales.reset_success": "Sales Data Reset Successfully",
        "sales.permanent_warning": "This action permanently deletes all historical order records.",
        "support.title": "Customer Support — Apna Market",
        "support.heading": "Customer Support",
        "support.subtitle": "Need help with an order, payment, or delivery? Create a support ticket or track your conversations.",
        "support.new_ticket_heading": "Create Support Ticket",
        "support.category_label": "Issue Category",
        "support.cat_order_issue": "Order Issue",
        "support.cat_payment_refund": "Payment & Refund",
        "support.cat_delivery_otp": "Delivery / OTP Issue",
        "support.cat_product_quality": "Product Quality",
        "support.cat_account_other": "Account & Other",
        "support.order_label": "Related Order (Optional)",
        "support.order_none": "No specific order / General inquiry",
        "support.subject_label": "Subject",
        "support.subject_placeholder": "Briefly describe your issue...",
        "support.description_label": "Issue Description",
        "support.description_placeholder": "Share full details so our team can help you quickly...",
        "support.submit_btn": "Submit Support Ticket",
        "support.submitting_btn": "Submitting...",
        "support.my_tickets_heading": "My Support Tickets",
        "support.no_tickets": "No support tickets yet",
        "support.no_tickets_desc": "Submit a ticket using the form and our team will respond promptly.",
        "support.status_open": "Open",
        "support.status_in_progress": "In Progress",
        "support.status_resolved": "Resolved",
        "support.status_closed": "Closed",
        "support.linked_order": "Order",
        "support.you_label": "You",
        "support.admin_label": "Admin Support",
        "support.reply_placeholder": "Write a reply...",
        "support.send_reply_btn": "Send Reply",
        "support.closed_notice": "This ticket is closed. Open a new ticket if you need further assistance.",
        "support.ticket_created": "Support ticket submitted! We will reply shortly.",
        "support.reply_sent": "Reply sent successfully.",
        "orders.cancel_note_pending": "You can cancel this order before it is confirmed.",
        "orders.cancel_note_confirmed": "You can cancel this order before processing begins.",
        "orders.cancel_note_processing": "Your order is being processed. Cancellation is no longer available.",
        "orders.cancel_note_shipped": "Your order has been shipped. Cancellation is unavailable.",
        "orders.cancel_note_delivered": "Your order has been delivered.",
        "orders.cancel_note_cancelled": "This order has been cancelled.",
        "orders.cancel_locked": "This order can no longer be cancelled because it has entered processing or a later stage.",
        "product.return_policy_returnable": "Returnable",
        "product.return_policy_non_returnable": "Non-Returnable",
        "returns.section_heading": "Return & Refund Requests",
        "returns.request_return_btn": "Request Return",
        "returns.modal_title": "Request Product Return",
        "returns.qty_label": "Return Quantity",
        "returns.reason_label": "Return Reason",
        "returns.desc_label": "Description (Optional)",
        "returns.desc_placeholder": "Describe the product issue clearly...",
        "returns.images_label": "Product Images (Optional)",
        "returns.cancel_btn": "Cancel",
        "returns.submit_btn": "Submit Return Request",
        "returns.refund_label": "Refund",
        "returns.ref_label": "Reference",
        "returns.rejection_label": "Rejection Reason",
        "returns.active_return_hint": "Return Active",
        "returns.fully_returned_hint": "Returned",
        "returns.window_expired_hint": "Return window closed",
        "returns.reason_damaged_product": "Damaged Product",
        "returns.reason_wrong_product": "Wrong Product Delivered",
        "returns.reason_defective_product": "Defective Product",
        "returns.reason_missing_items": "Missing Items",
        "returns.reason_not_as_described": "Product Not as Described",
        "returns.reason_other": "Other",
        "returns.status_requested": "Requested",
        "returns.status_approved": "Approved",
        "returns.status_rejected": "Rejected",
        "returns.status_pickup_scheduled": "Pickup Scheduled",
        "returns.status_item_received": "Item Received",
        "returns.status_refund_processing": "Refund Processing",
        "returns.status_refunded": "Refunded",
        "returns.status_closed": "Closed",
        "returns.refund_status_pending": "Pending",
        "returns.refund_status_processing": "Processing",
        "returns.refund_status_completed": "Completed",
        "returns.refund_status_failed": "Failed",
        "js.return_submitted": "Return request submitted successfully!",
        "ai.nav_catalog": "AI Catalog",
        "ai.nav_our_brand": "Our Brand",
        "ai.nav_brands": "Brands",
        "ai.nav_innovation_lab": "Innovation Lab",
        "ai.nav_compare": "Compare",
        "ai.nav_assistant": "AI Assistant",
        "ai.nav_warranty": "Warranty",
        "ai.nav_kb": "Help & Manuals",
        "ai.footer_tagline": "Own-brand AI hardware & verified smart gadgets.",
        "ai.hero_badge": "APNA MARKET • AI & SMART LIVING LAB",
        "ai.hero_title": "Next-Gen AI Products & Smart Gadgets",
        "ai.hero_subtitle": "Discover Apna Market own-brand AI hardware alongside certified smart home, wearable, robotics, and productivity devices with verified specifications.",
        "ai.shop_now": "Shop AI Catalog →",
        "ai.explore_innovation": "Explore Innovation Lab →",
        "ai.ask_ai": "Ask AI Assistant",
        "ai.own_brand_badge": "OWN BRAND",
        "ai.third_party_badge": "PARTNER BRAND",
        "ai.featured_heading": "Featured AI Products",
        "ai.own_brand_heading": "Our Own-Brand AI Series",
        "ai.third_party_heading": "Partner & Third-Party Smart Gadgets",
        "ai.best_sellers_heading": "Best Sellers",
        "ai.new_arrivals_heading": "New Arrivals",
        "ai.deals_heading": "Featured Deals & Offers",
        "ai.upcoming_lab_heading": "AI Product Lab — Upcoming Innovations",
        "ai.why_choose_heading": "Why Choose Apna Market",
        "ai.warranty_support_heading": "Warranty & Dedicated Device Support",
        "ai.reviews_heading": "Verified Customer Reviews",
        "ai.newsletter_heading": "Stay Updated on AI Launches",
        "ai.recently_viewed_heading": "Recently Viewed Products",
        "ai.personalized_heading": "Recommended for Your Setup",
        "ai.compare_add": "+ Compare",
        "ai.compare_added": "In Compare ✓",
        "ai.compare_selected": "to compare",
        "ai.compare_now": "Compare Now →",
        "ai.compare_clear": "Clear",
        "ai.compare_max": "You can compare up to 4 products at once.",
        "ai.chatbot_btn": "✨ AI Advisor",
        "ai.chatbot_title": "Apna Market AI Advisor",
        "ai.chatbot_welcome": "Ask me about budgets, voice control, smart home compatibility, or product recommendations.",
        "ai.chatbot_placeholder": "Ask e.g. Best AI gadget under ₹5000...",
        "ai.send_btn": "Send",
        "ai.thinking": "Analyzing catalog & verified specifications...",
        "ai.notify_me": "Notify Me",
        "ai.coming_soon_badge": "Upcoming Concept",
        "ai.register_warranty": "Register Product & Warranty"
      },
      "hi": {
        "nav.primary_nav": "मुख्य नेविगेशन",
        "nav.language": "भाषा",
        "nav.search_placeholder": "किराना, हार्डवेयर, उपहार खोजें...",
        "nav.search_label": "उत्पाद खोजें",
        "nav.search_btn": "खोजें",
        "nav.wishlist": "इच्छा-सूची",
        "nav.cart": "शॉपिंग कार्ट",
        "nav.cart_short": "कार्ट",
        "nav.profile": "मेरा खाता",
        "nav.my_profile": "मेरी प्रोफ़ाइल",
        "nav.my_orders": "मेरे ऑर्डर",
        "nav.saved_wishlist": "सहेजी गई इच्छा-सूची",
        "nav.customer_support": "ग्राहक सहायता",
        "nav.logout": "लॉगआउट",
        "nav.login": "लॉगिन",
        "nav.register": "रजिस्टर करें",
        "nav.home": "होम",
        "nav.brand_tagline": "किराना, हार्डवेयर और उपहार के लिए आपका विश्वसनीय स्टोर।",
        "nav.categories": "श्रेणियाँ",
        "nav.track_orders": "ऑर्डर ट्रैक करें",
        "nav.seller_portal": "दुकानदार पोर्टल",
        "nav.sell_on_apna": "Apna Market पर बेचें",
        "home.title": "Apna Market — ताज़ा किराना, हार्डवेयर और उपहार",
        "home.promotional_offers": "विशेष ऑफ़र",
        "home.banner_badge": "APNA MARKET में स्वागत है",
        "home.banner_title": "आपका चितेगांव मार्केट अब ऑनलाइन",
        "home.banner_subtitle": "घर बैठे ऑर्डर करें",
        "home.banner_alt": "Apna Market ऑफ़र",
        "home.shop_by_category_cta": "ऑफर देखें →",
        "home.shop_deals": "ऑफर देखें →",
        "home.prev_banner": "पिछला बैनर",
        "home.next_banner": "अगला बैनर",
        "home.shop_by_category": "श्रेणी के अनुसार खरीदें",
        "home.pick_category": "उत्पाद देखने के लिए एक श्रेणी चुनें",
        "home.item_singular": "उत्पाद",
        "home.item_plural": "उत्पाद",
        "home.coming_soon": "कैटलॉग जल्द ही आ रहा है",
        "home.coming_soon_desc": "स्टोर एडमिन द्वारा जोड़ी गई श्रेणियाँ यहाँ दिखाई देंगी।",
        "catalog.products_title": "उत्पाद",
        "catalog.products_found": "{total} उत्पाद मिले",
        "catalog.save_wishlist": "इच्छा-सूची में सहेजें",
        "catalog.save_wishlist_aria": "{name} को इच्छा-सूची में सहेजें",
        "catalog.add_to_cart": "कार्ट में जोड़ें",
        "catalog.out_of_stock": "स्टॉक समाप्त",
        "catalog.details": "विवरण",
        "catalog.place_order": "अभी खरीदें",
        "catalog.off_badge": "{pct}% छूट",
        "catalog.no_products": "कोई मिलता-जुलता उत्पाद नहीं मिला",
        "catalog.no_products_desc": "कृपया खोज शब्द बदलें या दूसरी श्रेणी देखें।",
        "catalog.browse_categories": "श्रेणियाँ देखें",
        "catalog.search_prefix": "खोज",
        "product.details_heading": "उत्पाद विवरण",
        "product.sku": "SKU",
        "product.price_label": "कीमत:",
        "product.save_pct": "{pct}% बचाएं",
        "product.in_stock_many": "स्टॉक में उपलब्ध ({count} उपलब्ध)",
        "product.hurry_left": "जल्दी करें! केवल {count} बचे हैं",
        "product.out_of_stock": "स्टॉक समाप्त",
        "product.default_desc": "Apna Market का गुणवत्ता-जाँचा गया उत्पाद।",
        "product.qty": "मात्रा:",
        "product.add_to_cart": "कार्ट में जोड़ें",
        "product.place_order": "अभी खरीदें",
        "product.unavailable": "फिलहाल अनुपलब्ध",
        "product.save_wishlist": "♥ इच्छा-सूची में सहेजें",
        "product.related_in": "{category} में संबंधित उत्पाद",
        "cart.title": "शॉपिंग कार्ट",
        "cart.stock_limit_msg": "स्टॉक में केवल {count} उपलब्ध हैं। कृपया मात्रा कम करें।",
        "cart.update_hint": "कार्ट अपडेट करें",
        "cart.remove": "हटाएं",
        "cart.order_summary": "ऑर्डर सारांश",
        "cart.total_mrp": "कुल MRP",
        "cart.product_discount": "उत्पाद छूट",
        "cart.cart_subtotal": "कार्ट उप-योग",
        "cart.shipping_charge": "डिलीवरी शुल्क",
        "cart.min_order_label": "न्यूनतम ऑर्डर राशि",
        "cart.not_applicable": "लागू नहीं",
        "cart.final_payable": "कुल देय राशि",
        "cart.min_order_title": "न्यूनतम ऑर्डर राशि {amount} है।",
        "cart.min_order_add_place": "अपना ऑर्डर कन्फर्म करने के लिए {remaining} और जोड़ें।",
        "cart.proceed_checkout": "चेकआउट",
        "cart.proceed_checkout_arrow": "चेकआउट पर जाएं →",
        "cart.stock_issue_checkout": "कुछ उत्पाद उपलब्ध स्टॉक से अधिक हैं। कृपया मात्रा सुधारें।",
        "cart.empty_title": "आपका कार्ट खाली है",
        "cart.empty_desc": "खरीदारी शुरू करने के लिए किराना, हार्डवेयर या उपहार जोड़ें।",
        "cart.continue_shopping": "खरीदारी जारी रखें",
        "checkout.title": "चेकआउट — Apna Market",
        "checkout.heading": "सुरक्षित चेकआउट",
        "checkout.empty_title": "आपका कार्ट खाली है",
        "checkout.shop_now": "अभी खरीदें",
        "checkout.step_address": "1. डिलीवरी पता",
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
        "checkout.order_summary": "ऑर्डर पुष्टि सारांश",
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
        "orders.title": "मेरे ऑर्डर — Apna Market",
        "orders.heading": "मेरे ऑर्डर का इतिहास",
        "orders.order_prefix": "ऑर्डर #",
        "orders.placed_on": "ऑर्डर दिनांक:",
        "orders.method": "माध्यम:",
        "orders.payment": "भुगतान:",
        "orders.status_label": "ऑर्डर स्थिति:",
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
        "orders.method_cod": "कैश ऑन डिलीवरी (COD)",
        "orders.method_razorpay": "Razorpay",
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
        "wishlist.title": "मेरी इच्छा-सूची — Apna Market",
        "wishlist.heading": "मेरी इच्छा-सूची",
        "wishlist.move_to_cart": "कार्ट में ले जाएं",
        "wishlist.out_of_stock": "स्टॉक समाप्त",
        "wishlist.remove": "हटाएं",
        "wishlist.empty_title": "आपकी इच्छा-सूची खाली है",
        "wishlist.empty_desc": "बाद के लिए सहेजने हेतु किसी भी उत्पाद पर दिल के आइकन पर टैप करें।",
        "wishlist.explore_categories": "श्रेणियाँ देखें",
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
        "auth.customer_tab": "ग्राहक",
        "auth.shopkeeper_tab": "दुकानदार",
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
        "shops.shop_by_store": "स्टोर के अनुसार खरीदें",
        "shops.pick_store": "श्रेणी के अनुसार सत्यापित स्थानीय दुकानें देखें",
        "shops.visit_shop": "दुकान देखें",
        "shops.sell_cta": "दुकानदार बनें →",
        "shops.seller_login": "दुकानदार लॉगिन",
        "shops.all_shops_filter": "सभी स्वीकृत दुकानें",
        "shops.filter_by_shop": "दुकान के अनुसार फ़िल्टर करें",
        "shops.no_shops": "कोई दुकान उपलब्ध नहीं है",
        "shops.no_shops_desc": "एडमिन द्वारा जोड़ी गई सक्रिय दुकानें यहाँ दिखाई देंगी।",
        "shops.default_desc": "विश्वसनीय स्थानीय दुकान से गुणवत्तापूर्ण उत्पाद।",
        "shops.category_shops_heading": "इस श्रेणी की दुकानें",
        "shops.no_category_shops": "इस श्रेणी में अभी कोई सक्रिय दुकान उपलब्ध नहीं है।",
        "shops.search_shops": "दुकान खोजें...",
        "shops.search_btn": "दुकान खोजें",
        "shops.clear_search": "हटाएं",
        "shops.shop_products": "दुकान के उत्पाद",
        "shops.search_in_shop": "इस दुकान में उत्पाद खोजें...",
        "shops.no_shop_products": "इस दुकान में अभी कोई उत्पाद उपलब्ध नहीं है।",
        "shops.store_label": "दुकान",
        "shops.manage_shops": "दुकान प्रबंधन",
        "shops.add_shop": "दुकान जोड़ें",
        "shops.edit_shop": "दुकान संपादित करें",
        "shops.delete_shop": "दुकान हटाएं",
        "shops.shop_name": "दुकान का नाम",
        "shops.shop_description": "दुकान का विवरण",
        "shops.select_category": "श्रेणी चुनें",
        "shops.sort_newest": "नवीनतम पहले",
        "shops.sort_price_asc": "कीमत: कम से अधिक",
        "shops.sort_price_desc": "कीमत: अधिक से कम",
        "shops.sort_name_asc": "नाम: A से Z",
        "shops.more_shops": "और दुकानें देखें →",
        "shops.all_shops_title": "सभी दुकानें — अपना मार्केट",
        "shops.all_shops_heading": "सभी स्वीकृत दुकानें",
        "shops.all_shops_subtitle": "हर श्रेणी में विश्वसनीय स्थानीय दुकानें देखें",
        "shops.shops_found": "{total} दुकान(ें) उपलब्ध",
        "shops.all_categories": "सभी श्रेणियां",
        "shops.filter_by_category": "श्रेणी के अनुसार फ़िल्टर करें",
        "shops.back_to_home": "← होम पर वापस जाएं",
        "shipping.conditions_heading": "वर्तमान शिपिंग नियम",
        "shipping.settings": "शिपिंग सेटिंग्स",
        "shipping.save_settings": "शिपिंग सेटिंग्स सहेजें",
        "shipping.reset_defaults": "डिफ़ॉल्ट मान पर रीसेट करें",
        "shipping.order_not_allowed": "ऑर्डर की अनुमति नहीं",
        "shipping.below_min": "{min} से कम: ऑर्डर की अनुमति नहीं",
        "shipping.tier_range": "{min} – {max}: {charge}",
        "shipping.tier_above": "{min} से ऊपर: {charge}",
        "sales.reset_data": "बिक्री डेटा रीसेट करें",
        "sales.reset_confirmation": "रीसेट की पुष्टि",
        "sales.reset_success": "बिक्री डेटा सफलतापूर्वक रीसेट हो गया",
        "sales.permanent_warning": "यह क्रिया सभी पुराने ऑर्डर रिकॉर्ड स्थायी रूप से हटा देगी।",
        "support.title": "ग्राहक सहायता — Apna Market",
        "support.heading": "ग्राहक सहायता",
        "support.subtitle": "ऑर्डर, भुगतान या डिलीवरी में मदद चाहिए? सहायता टिकट बनाएं या अपनी बातचीत ट्रैक करें।",
        "support.new_ticket_heading": "सहायता टिकट बनाएं",
        "support.category_label": "समस्या की श्रेणी",
        "support.cat_order_issue": "ऑर्डर समस्या",
        "support.cat_payment_refund": "भुगतान और रिफ़ंड",
        "support.cat_delivery_otp": "डिलीवरी / OTP समस्या",
        "support.cat_product_quality": "उत्पाद गुणवत्ता",
        "support.cat_account_other": "खाता और अन्य",
        "support.order_label": "संबंधित ऑर्डर (वैकल्पिक)",
        "support.order_none": "कोई विशेष ऑर्डर नहीं / सामान्य प्रश्न",
        "support.subject_label": "विषय",
        "support.subject_placeholder": "अपनी समस्या संक्षेप में लिखें...",
        "support.description_label": "समस्या का विवरण",
        "support.description_placeholder": "पूरी जानकारी लिखें ताकि हमारी टीम जल्दी मदद कर सके...",
        "support.submit_btn": "सहायता टिकट सबमिट करें",
        "support.submitting_btn": "सबमिट हो रहा है...",
        "support.my_tickets_heading": "मेरे सहायता टिकट",
        "support.no_tickets": "अभी कोई सहायता टिकट नहीं है",
        "support.no_tickets_desc": "फ़ॉर्म से टिकट सबमिट करें और हमारी टीम जल्द जवाब देगी।",
        "support.status_open": "खुला",
        "support.status_in_progress": "प्रगति पर",
        "support.status_resolved": "हल हो गया",
        "support.status_closed": "बंद",
        "support.linked_order": "ऑर्डर",
        "support.you_label": "आप",
        "support.admin_label": "एडमिन सहायता",
        "support.reply_placeholder": "उत्तर लिखें...",
        "support.send_reply_btn": "उत्तर भेजें",
        "support.closed_notice": "यह टिकट बंद है। अधिक सहायता के लिए कृपया नया टिकट बनाएं।",
        "support.ticket_created": "सहायता टिकट सबमिट हो गया! हम जल्द जवाब देंगे।",
        "support.reply_sent": "उत्तर सफलतापूर्वक भेजा गया।",
        "orders.cancel_note_pending": "पुष्टि होने से पहले आप इस ऑर्डर को रद्द कर सकते हैं।",
        "orders.cancel_note_confirmed": "प्रोसेसिंग शुरू होने से पहले आप इस ऑर्डर को रद्द कर सकते हैं।",
        "orders.cancel_note_processing": "आपका ऑर्डर प्रोसेस किया जा रहा है। अब इसे रद्द नहीं किया जा सकता।",
        "orders.cancel_note_shipped": "आपका ऑर्डर शिप हो चुका है। अब रद्दीकरण उपलब्ध नहीं है।",
        "orders.cancel_note_delivered": "आपका ऑर्डर डिलीवर हो चुका है।",
        "orders.cancel_note_cancelled": "यह ऑर्डर रद्द कर दिया गया है।",
        "orders.cancel_locked": "यह ऑर्डर अब रद्द नहीं किया जा सकता क्योंकि यह प्रोसेसिंग या उसके बाद के चरण में पहुंच चुका है।",
        "product.return_policy_returnable": "वापसी योग्य",
        "product.return_policy_non_returnable": "वापसी अयोग्य",
        "returns.section_heading": "रिटर्न और रिफ़ंड अनुरोध",
        "returns.request_return_btn": "रिटर्न अनुरोध करें",
        "returns.modal_title": "उत्पाद रिटर्न अनुरोध",
        "returns.qty_label": "रिटर्न मात्रा",
        "returns.reason_label": "रिटर्न का कारण",
        "returns.desc_label": "विवरण (वैकल्पिक)",
        "returns.desc_placeholder": "उत्पाद की समस्या विस्तार से लिखें...",
        "returns.images_label": "उत्पाद की तस्वीरें (वैकल्पिक)",
        "returns.cancel_btn": "रद्द करें",
        "returns.submit_btn": "रिटर्न अनुरोध सबमिट करें",
        "returns.refund_label": "रिफ़ंड",
        "returns.ref_label": "संदर्भ",
        "returns.rejection_label": "अस्वीकृति कारण",
        "returns.active_return_hint": "रिटर्न सक्रिय",
        "returns.fully_returned_hint": "वापस किया गया",
        "returns.window_expired_hint": "रिटर्न अवधि समाप्त",
        "returns.reason_damaged_product": "क्षतिग्रस्त उत्पाद",
        "returns.reason_wrong_product": "गलत उत्पाद डिलीवर हुआ",
        "returns.reason_defective_product": "दोषपूर्ण उत्पाद",
        "returns.reason_missing_items": "कम सामान प्राप्त हुआ",
        "returns.reason_not_as_described": "उत्पाद विवरण से मेल नहीं खाता",
        "returns.reason_other": "अन्य",
        "returns.status_requested": "अनुरोधित",
        "returns.status_approved": "स्वीकृत",
        "returns.status_rejected": "अस्वीकृत",
        "returns.status_pickup_scheduled": "पिकअप शेड्यूल",
        "returns.status_item_received": "वस्तु प्राप्त",
        "returns.status_refund_processing": "रिफ़ंड प्रक्रियाधीन",
        "returns.status_refunded": "रिफ़ंड पूरा",
        "returns.status_closed": "बंद",
        "returns.refund_status_pending": "लंबित",
        "returns.refund_status_processing": "प्रक्रियाधीन",
        "returns.refund_status_completed": "पूर्ण",
        "returns.refund_status_failed": "विफल",
        "js.return_submitted": "रिटर्न अनुरोध सफलतापूर्वक सबमिट हो गया!",
        "ai.nav_catalog": "AI कैटलॉग",
        "ai.nav_our_brand": "हमारा ब्रांड",
        "ai.nav_brands": "ब्रांड्स",
        "ai.nav_innovation_lab": "इनोवेशन लैब",
        "ai.nav_compare": "तुलना करें",
        "ai.nav_assistant": "AI सलाहकार",
        "ai.nav_warranty": "वारंटी",
        "ai.nav_kb": "मैनुअल और सहायता",
        "ai.footer_tagline": "हमारा अपना AI हार्डवेयर और सत्यापित स्मार्ट गैजेट्स।",
        "ai.hero_badge": "APNA MARKET • AI और स्मार्ट लिविंग लैब",
        "ai.hero_title": "नई पीढ़ी के AI उत्पाद और स्मार्ट गैजेट्स",
        "ai.hero_subtitle": "Apna Market के स्व-निर्मित AI हार्डवेयर के साथ स्मार्ट होम, वियरेबल और उत्पादकता उपकरण प्रमाणित स्पेसिफिकेशन्स के साथ खरीदें।",
        "ai.shop_now": "AI कैटलॉग देखें →",
        "ai.explore_innovation": "इनोवेशन लैब देखें →",
        "ai.ask_ai": "AI सलाहकार से पूछें",
        "ai.own_brand_badge": "हमारा ब्रांड",
        "ai.third_party_badge": "पार्टनर ब्रांड",
        "ai.featured_heading": "प्रमुख AI उत्पाद",
        "ai.own_brand_heading": "हमारे अपने ब्रांड के AI उत्पाद",
        "ai.third_party_heading": "पार्टनर ब्रांड के स्मार्ट गैजेट्स",
        "ai.best_sellers_heading": "सर्वाधिक बिकने वाले उत्पाद",
        "ai.new_arrivals_heading": "नए आगमन",
        "ai.deals_heading": "विशेष डील्स और ऑफ़र",
        "ai.upcoming_lab_heading": "AI प्रोडक्ट लैब — आगामी नवाचार",
        "ai.why_choose_heading": "Apna Market क्यों चुनें",
        "ai.warranty_support_heading": "वारंटी और समर्पित डिवाइस सहायता",
        "ai.reviews_heading": "ग्राहकों की समीक्षाएं",
        "ai.newsletter_heading": "नए AI लॉन्च की जानकारी पाएं",
        "ai.recently_viewed_heading": "हाल ही में देखे गए उत्पाद",
        "ai.personalized_heading": "आपके लिए सुझाव",
        "ai.compare_add": "+ तुलना",
        "ai.compare_added": "तुलना में ✓",
        "ai.compare_selected": "तुलना हेतु",
        "ai.compare_now": "तुलना करें →",
        "ai.compare_clear": "साफ़ करें",
        "ai.compare_max": "एक बार में अधिकतम 4 उत्पादों की तुलना की जा सकती है।",
        "ai.chatbot_btn": "✨ AI सलाहकार",
        "ai.chatbot_title": "Apna Market AI सलाहकार",
        "ai.chatbot_welcome": "बजट, वॉइस कंट्रोल, स्मार्ट होम या उत्पाद सुझाव के बारे में पूछें।",
        "ai.chatbot_placeholder": "जैसे: ₹5000 में छात्र के लिए AI गैजेट...",
        "ai.send_btn": "भेजें",
        "ai.thinking": "उत्पाद और प्रमाणित विवरण जाँच रहे हैं...",
        "ai.notify_me": "लॉन्च सूचना पाएं",
        "ai.coming_soon_badge": "आगामी उत्पाद",
        "ai.register_warranty": "उत्पाद और वारंटी पंजीकरण"
      },
      "mr": {
        "nav.primary_nav": "मुख्य नेव्हिगेशन",
        "nav.language": "भाषा",
        "nav.search_placeholder": "किराणा, हार्डवेअर, भेटवस्तू शोधा...",
        "nav.search_label": "उत्पादने शोधा",
        "nav.search_btn": "शोधा",
        "nav.wishlist": "विशलिस्ट",
        "nav.cart": "शॉपिंग कार्ट",
        "nav.cart_short": "कार्ट",
        "nav.profile": "माझे खाते",
        "nav.my_profile": "माझी प्रोफाइल",
        "nav.my_orders": "माझ्या ऑर्डर्स",
        "nav.saved_wishlist": "जतन केलेली विशलिस्ट",
        "nav.customer_support": "ग्राहक सहाय्य",
        "nav.logout": "लॉगआउट",
        "nav.login": "लॉगिन",
        "nav.register": "नोंदणी करा",
        "nav.home": "मुख्यपृष्ठ",
        "nav.brand_tagline": "किराणा, हार्डवेअर आणि भेटवस्तूंसाठी तुमचे विश्वासू स्टोअर.",
        "nav.categories": "श्रेण्या",
        "nav.track_orders": "ऑर्डर ट्रॅक करा",
        "nav.seller_portal": "दुकानदार पोर्टल",
        "nav.sell_on_apna": "Apna Market वर विका",
        "home.title": "Apna Market — ताजा किराणा, हार्डवेअर आणि भेटवस्तू",
        "home.promotional_offers": "विशेष ऑफर्स",
        "home.banner_badge": "APNA MARKET मध्ये स्वागत आहे",
        "home.banner_title": "तुमचा चितेगाव मार्केट आता ऑनलाइन",
        "home.banner_subtitle": "घरबसल्या ऑर्डर करा",
        "home.banner_alt": "Apna Market ऑफर्स",
        "home.shop_by_category_cta": "ऑफर्स पहा →",
        "home.shop_deals": "ऑफर्स पहा →",
        "home.prev_banner": "मागील बॅनर",
        "home.next_banner": "पुढील बॅनर",
        "home.shop_by_category": "श्रेणीनुसार खरेदी करा",
        "home.pick_category": "उत्पादने पाहण्यासाठी श्रेणी निवडा",
        "home.item_singular": "वस्तू",
        "home.item_plural": "वस्तू",
        "home.coming_soon": "कॅटलॉग लवकरच येत आहे",
        "home.coming_soon_desc": "स्टोअर प्रशासकाने जोडलेल्या श्रेण्या येथे दिसतील.",
        "catalog.products_title": "उत्पादने",
        "catalog.products_found": "{total} उत्पादने आढळली",
        "catalog.save_wishlist": "विशलिस्टमध्ये जतन करा",
        "catalog.save_wishlist_aria": "{name} विशलिस्टमध्ये जतन करा",
        "catalog.add_to_cart": "कार्टमध्ये जोडा",
        "catalog.out_of_stock": "स्टॉक संपला",
        "catalog.details": "तपशील",
        "catalog.place_order": "आता खरेदी करा",
        "catalog.off_badge": "{pct}% सूट",
        "catalog.no_products": "जुळणारी उत्पादने सापडली नाहीत",
        "catalog.no_products_desc": "कृपया शोध शब्द बदला किंवा दुसरी श्रेणी पहा.",
        "catalog.browse_categories": "श्रेण्या पहा",
        "catalog.search_prefix": "शोध",
        "product.details_heading": "उत्पादन तपशील",
        "product.sku": "SKU",
        "product.price_label": "किंमत:",
        "product.save_pct": "{pct}% बचत",
        "product.in_stock_many": "स्टॉकमध्ये उपलब्ध ({count} उपलब्ध)",
        "product.hurry_left": "त्वरा करा! फक्त {count} शिल्लक",
        "product.out_of_stock": "स्टॉक संपला",
        "product.default_desc": "Apna Market कडील गुणवत्ता-तपासलेले उत्पादन.",
        "product.qty": "प्रमाण:",
        "product.add_to_cart": "कार्टमध्ये जोडा",
        "product.place_order": "आता खरेदी करा",
        "product.unavailable": "सध्या अनुपलब्ध",
        "product.save_wishlist": "♥ विशलिस्टमध्ये जतन करा",
        "product.related_in": "{category} मधील संबंधित उत्पादने",
        "cart.title": "शॉपिंग कार्ट",
        "cart.stock_limit_msg": "स्टॉकमध्ये फक्त {count} उपलब्ध आहेत. कृपया प्रमाण कमी करा.",
        "cart.update_hint": "कार्ट अपडेट करा",
        "cart.remove": "काढा",
        "cart.order_summary": "ऑर्डर सारांश",
        "cart.total_mrp": "एकूण MRP",
        "cart.product_discount": "उत्पादन सूट",
        "cart.cart_subtotal": "कार्ट उप-बेरीज",
        "cart.shipping_charge": "डिलिव्हरी शुल्क",
        "cart.min_order_label": "किमान ऑर्डर रक्कम",
        "cart.not_applicable": "लागू नाही",
        "cart.final_payable": "अंतिम देय रक्कम",
        "cart.min_order_title": "किमान ऑर्डर रक्कम {amount} आहे.",
        "cart.min_order_add_place": "तुमची ऑर्डर निश्चित करण्यासाठी आणखी {remaining} जोडा.",
        "cart.proceed_checkout": "चेकआउट",
        "cart.proceed_checkout_arrow": "चेकआउटवर जा →",
        "cart.stock_issue_checkout": "काही वस्तू उपलब्ध स्टॉकपेक्षा जास्त आहेत. कृपया प्रमाण बदला.",
        "cart.empty_title": "तुमचे कार्ट रिकामे आहे",
        "cart.empty_desc": "खरेदी सुरू करण्यासाठी किराणा, हार्डवेअर किंवा भेटवस्तू जोडा.",
        "cart.continue_shopping": "खरेदी सुरू ठेवा",
        "checkout.title": "चेकआउट — Apna Market",
        "checkout.heading": "सुरक्षित चेकआउट",
        "checkout.empty_title": "तुमचे कार्ट रिकामे आहे",
        "checkout.shop_now": "आता खरेदी करा",
        "checkout.step_address": "1. डिलिव्हरी पत्ता",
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
        "checkout.order_summary": "ऑर्डर पुष्टीकरण सारांश",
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
        "orders.title": "माझ्या ऑर्डर्स — Apna Market",
        "orders.heading": "माझ्या ऑर्डर्सचा इतिहास",
        "orders.order_prefix": "ऑर्डर #",
        "orders.placed_on": "ऑर्डर दिनांक:",
        "orders.method": "पद्धत:",
        "orders.payment": "पेमेंट:",
        "orders.status_label": "ऑर्डर स्थिती:",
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
        "orders.method_cod": "कॅश ऑन डिलिव्हरी (COD)",
        "orders.method_razorpay": "Razorpay",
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
        "wishlist.title": "माझी विशलिस्ट — Apna Market",
        "wishlist.heading": "माझी विशलिस्ट",
        "wishlist.move_to_cart": "कार्टमध्ये हलवा",
        "wishlist.out_of_stock": "स्टॉक संपला",
        "wishlist.remove": "काढा",
        "wishlist.empty_title": "तुमची विशलिस्ट रिकामी आहे",
        "wishlist.empty_desc": "नंतरसाठी जतन करण्यासाठी कोणत्याही उत्पादनावरील हृदयाच्या आयकॉनवर टॅप करा.",
        "wishlist.explore_categories": "श्रेण्या पहा",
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
        "profile.view_orders": "माझ्या ऑर्डर्स पहा →",
        "profile.logout": "लॉगआउट",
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
        "auth.customer_tab": "ग्राहक",
        "auth.shopkeeper_tab": "दुकानदार",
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
        "shops.shop_by_store": "दुकानानुसार खरेदी करा",
        "shops.pick_store": "श्रेणीनुसार प्रमाणित स्थानिक दुकाने पहा",
        "shops.visit_shop": "दुकान पहा",
        "shops.sell_cta": "दुकानदार व्हा →",
        "shops.seller_login": "दुकानदार लॉगिन",
        "shops.all_shops_filter": "सर्व मान्यताप्राप्त दुकाने",
        "shops.filter_by_shop": "दुकानानुसार फिल्टर करा",
        "shops.no_shops": "सध्या कोणतेही दुकान उपलब्ध नाही",
        "shops.no_shops_desc": "प्रशासकांनी जोडलेली सक्रिय दुकाने येथे दिसतील.",
        "shops.default_desc": "विश्वासू स्थानिक दुकानातील दर्जेदार उत्पादने.",
        "shops.category_shops_heading": "या श्रेणीतील दुकाने",
        "shops.no_category_shops": "या श्रेणीत अद्याप कोणतीही सक्रिय दुकाने नाहीत.",
        "shops.search_shops": "दुकान शोधा...",
        "shops.search_btn": "दुकाने शोधा",
        "shops.clear_search": "साफ करा",
        "shops.shop_products": "दुकानातील उत्पादने",
        "shops.search_in_shop": "या दुकानातील उत्पादने शोधा...",
        "shops.no_shop_products": "या दुकानात अद्याप कोणतीही उत्पादने नाहीत.",
        "shops.store_label": "दुकान",
        "shops.manage_shops": "दुकान व्यवस्थापन",
        "shops.add_shop": "दुकान जोडा",
        "shops.edit_shop": "दुकान संपादित करा",
        "shops.delete_shop": "दुकान हटवा",
        "shops.shop_name": "दुकानाचे नाव",
        "shops.shop_description": "दुकानाचे वर्णन",
        "shops.select_category": "श्रेणी निवडा",
        "shops.sort_newest": "नवीनतम प्रथम",
        "shops.sort_price_asc": "किंमत: कमी ते जास्त",
        "shops.sort_price_desc": "किंमत: जास्त ते कमी",
        "shops.sort_name_asc": "नाव: A ते Z",
        "shops.more_shops": "आणखी दुकाने पहा →",
        "shops.all_shops_title": "सर्व दुकाने — अपना मार्केट",
        "shops.all_shops_heading": "सर्व मान्यताप्राप्त दुकाने",
        "shops.all_shops_subtitle": "प्रत्येक श्रेणीतील विश्वासू स्थानिक दुकाने पहा",
        "shops.shops_found": "{total} दुकान(े) उपलब्ध",
        "shops.all_categories": "सर्व श्रेण्या",
        "shops.filter_by_category": "श्रेणीनुसार फिल्टर करा",
        "shops.back_to_home": "← मुख्यपृष्ठावर परत जा",
        "shipping.conditions_heading": "सध्याच्या शिपिंग अटी",
        "shipping.settings": "शिपिंग सेटिंग्ज",
        "shipping.save_settings": "शिपिंग सेटिंग्ज जतन करा",
        "shipping.reset_defaults": "डीफॉल्ट मूल्यांवर रीसेट करा",
        "shipping.order_not_allowed": "ऑर्डरला परवानगी नाही",
        "shipping.below_min": "{min} पेक्षा कमी: ऑर्डरला परवानगी नाही",
        "shipping.tier_range": "{min} – {max}: {charge}",
        "shipping.tier_above": "{min} पेक्षा जास्त: {charge}",
        "sales.reset_data": "विक्री डेटा रीसेट करा",
        "sales.reset_confirmation": "रीसेट पुष्टीकरण",
        "sales.reset_success": "विक्री डेटा यशस्वीरित्या रीसेट झाला",
        "sales.permanent_warning": "ही क्रिया सर्व जुने ऑर्डर रेकॉर्ड कायमस्वरूपी हटवेल.",
        "support.title": "ग्राहक सहाय्य — Apna Market",
        "support.heading": "ग्राहक सहाय्य",
        "support.subtitle": "ऑर्डर, पेमेंट किंवा डिलिव्हरीसाठी मदत हवी आहे का? मदत तिकीट तयार करा किंवा संभाषण ट्रॅक करा.",
        "support.new_ticket_heading": "मदत तिकीट तयार करा",
        "support.category_label": "समस्येची श्रेणी",
        "support.cat_order_issue": "ऑर्डर समस्या",
        "support.cat_payment_refund": "पेमेंट आणि परतावा",
        "support.cat_delivery_otp": "डिलिव्हरी / OTP समस्या",
        "support.cat_product_quality": "उत्पादन गुणवत्ता",
        "support.cat_account_other": "खाते आणि इतर",
        "support.order_label": "संबंधित ऑर्डर (ऐच्छिक)",
        "support.order_none": "कोणतीही विशिष्ट ऑर्डर नाही / सामान्य शंका",
        "support.subject_label": "विषय",
        "support.subject_placeholder": "तुमची समस्या थोडक्यात लिहा...",
        "support.description_label": "समस्येचे तपशील",
        "support.description_placeholder": "आमच्या टीमला लवकर मदत करता यावी म्हणून पूर्ण तपशील द्या...",
        "support.submit_btn": "मदत तिकीट सबमिट करा",
        "support.submitting_btn": "सबमिट होत आहे...",
        "support.my_tickets_heading": "माझी मदत तिकिटे",
        "support.no_tickets": "अद्याप कोणतेही मदत तिकीट नाही",
        "support.no_tickets_desc": "फॉर्मद्वारे तिकीट सबमिट करा आणि आमची टीम लवकरच उत्तर देईल.",
        "support.status_open": "खुले",
        "support.status_in_progress": "प्रगतीपथावर",
        "support.status_resolved": "सोडवले",
        "support.status_closed": "बंद",
        "support.linked_order": "ऑर्डर",
        "support.you_label": "तुम्ही",
        "support.admin_label": "अॅडमिन सहाय्य",
        "support.reply_placeholder": "उत्तर लिहा...",
        "support.send_reply_btn": "उत्तर पाठवा",
        "support.closed_notice": "हे तिकीट बंद आहे. पुढील मदतीसाठी कृपया नवीन तिकीट तयार करा.",
        "support.ticket_created": "मदत तिकीट सबमिट झाले! आम्ही लवकरच उत्तर देऊ.",
        "support.reply_sent": "उत्तर यशस्वीरित्या पाठवले.",
        "orders.cancel_note_pending": "ऑर्डर निश्चित होण्यापूर्वी तुम्ही ही ऑर्डर रद्द करू शकता.",
        "orders.cancel_note_confirmed": "प्रक्रिया सुरू होण्यापूर्वी तुम्ही ही ऑर्डर रद्द करू शकता.",
        "orders.cancel_note_processing": "तुमच्या ऑर्डरवर प्रक्रिया सुरू आहे. आता ऑर्डर रद्द करता येणार नाही.",
        "orders.cancel_note_shipped": "तुमची ऑर्डर पाठवली आहे. आता ऑर्डर रद्द करता येत नाही.",
        "orders.cancel_note_delivered": "तुमची ऑर्डर डिलिव्हर झाली आहे.",
        "orders.cancel_note_cancelled": "ही ऑर्डर रद्द करण्यात आली आहे.",
        "orders.cancel_locked": "ही ऑर्डर प्रक्रिया किंवा पुढील टप्प्यात गेल्यामुळे आता रद्द करता येणार नाही.",
        "product.return_policy_returnable": "परत करण्यायोग्य",
        "product.return_policy_non_returnable": "परत न करण्यायोग्य",
        "returns.section_heading": "परतावा आणि रिफंड विनंत्या",
        "returns.request_return_btn": "परतावा विनंती करा",
        "returns.modal_title": "उत्पादन परतावा विनंती",
        "returns.qty_label": "परतावा प्रमाण",
        "returns.reason_label": "परताव्याचे कारण",
        "returns.desc_label": "तपशील (ऐच्छिक)",
        "returns.desc_placeholder": "उत्पादनाची समस्या स्पष्टपणे लिहा...",
        "returns.images_label": "उत्पादनाचे फोटो (ऐच्छिक)",
        "returns.cancel_btn": "रद्द करा",
        "returns.submit_btn": "परतावा विनंती सबमिट करा",
        "returns.refund_label": "रिफंड",
        "returns.ref_label": "संदर्भ",
        "returns.rejection_label": "नकार कारण",
        "returns.active_return_hint": "परतावा सुरू",
        "returns.fully_returned_hint": "परत केले",
        "returns.window_expired_hint": "परतावा कालावधी संपला",
        "returns.reason_damaged_product": "नुकसान झालेले उत्पादन",
        "returns.reason_wrong_product": "चुकीचे उत्पादन डिलिव्हर झाले",
        "returns.reason_defective_product": "दोषपूर्ण उत्पादन",
        "returns.reason_missing_items": "कमी वस्तू मिळाल्या",
        "returns.reason_not_as_described": "वर्णनानुसार उत्पादन नाही",
        "returns.reason_other": "इतर",
        "returns.status_requested": "विनंती केली",
        "returns.status_approved": "मंजूर",
        "returns.status_rejected": "नाकारले",
        "returns.status_pickup_scheduled": "पिकअप नियोजित",
        "returns.status_item_received": "वस्तू प्राप्त",
        "returns.status_refund_processing": "रिफंड प्रक्रियेत",
        "returns.status_refunded": "रिफंड पूर्ण",
        "returns.status_closed": "बंद",
        "returns.refund_status_pending": "प्रलंबित",
        "returns.refund_status_processing": "प्रक्रियेत",
        "returns.refund_status_completed": "पूर्ण",
        "returns.refund_status_failed": "अयशस्वी",
        "js.return_submitted": "परतावा विनंती यशस्वीरित्या सबमिट झाली!",
        "ai.nav_catalog": "AI कॅटलॉग",
        "ai.nav_our_brand": "आमचा ब्रँड",
        "ai.nav_brands": "ब्रँड्स",
        "ai.nav_innovation_lab": "इनोव्हेशन लॅब",
        "ai.nav_compare": "तुलना करा",
        "ai.nav_assistant": "AI सल्लागार",
        "ai.nav_warranty": "वॉरंटी",
        "ai.nav_kb": "मॅन्युअल आणि मदत",
        "ai.footer_tagline": "स्वतःचा AI हार्डवेअर आणि प्रमाणित स्मार्ट गॅझेट्स.",
        "ai.hero_badge": "APNA MARKET • AI आणि स्मार्ट लिव्हिंग लॅब",
        "ai.hero_title": "नवीन पिढीची AI उत्पादने आणि स्मार्ट गॅझेट्स",
        "ai.hero_subtitle": "Apna Market ची स्वतःची AI उपकरणे आणि विश्वासू पार्टनर ब्रँड्सची स्मार्ट होम, वेअरेबल व रोबोटिक्स उत्पादने प्रमाणित माहितीसह मिळवा.",
        "ai.shop_now": "AI कॅटलॉग पहा →",
        "ai.explore_innovation": "इनोव्हेशन लॅब पहा →",
        "ai.ask_ai": "AI सल्लागार विचारा",
        "ai.own_brand_badge": "आमचा ब्रँड",
        "ai.third_party_badge": "पार्टनर ब्रँड",
        "ai.featured_heading": "वैशिष्ट्यपूर्ण AI उत्पादने",
        "ai.own_brand_heading": "आमच्या स्वतःच्या ब्रँडची AI उत्पादने",
        "ai.third_party_heading": "पार्टनर ब्रँड्सची स्मार्ट गॅझेट्स",
        "ai.best_sellers_heading": "सर्वाधिक विक्री होणारी उत्पादने",
        "ai.new_arrivals_heading": "नवीन आवक",
        "ai.deals_heading": "खास डील्स आणि ऑफर्स",
        "ai.upcoming_lab_heading": "AI प्रॉडक्ट लॅब — आगामी नवकल्पना",
        "ai.why_choose_heading": "Apna Market का निवडावे",
        "ai.warranty_support_heading": "वॉरंटी आणि समर्पित डिव्हाइस सहाय्य",
        "ai.reviews_heading": "ग्राहक अभिप्राय",
        "ai.newsletter_heading": "नवीन AI लाँचची माहिती मिळवा",
        "ai.recently_viewed_heading": "अलीकडे पाहिलेली उत्पादने",
        "ai.personalized_heading": "तुमच्यासाठी शिफारसी",
        "ai.compare_add": "+ तुलना",
        "ai.compare_added": "तुलनेत ✓",
        "ai.compare_selected": "तुलनेसाठी",
        "ai.compare_now": "तुलना पहा →",
        "ai.compare_clear": "साफ करा",
        "ai.compare_max": "एकाच वेळी कमाल 4 उत्पादनांची तुलना करता येते.",
        "ai.chatbot_btn": "✨ AI सल्लागार",
        "ai.chatbot_title": "Apna Market AI सल्लागार",
        "ai.chatbot_welcome": "बजेट, व्हॉइस कंट्रोल, स्मार्ट होम किंवा उत्पादन शिफारसीबद्दल विचारा.",
        "ai.chatbot_placeholder": "उदा: ₹5000 मधील विद्यार्थी AI गॅझेट...",
        "ai.send_btn": "पाठवा",
        "ai.thinking": "कॅटलॉग आणि प्रमाणित तपशील तपासत आहे...",
        "ai.notify_me": "सूचना मिळवा",
        "ai.coming_soon_badge": "आगामी संकल्पना",
        "ai.register_warranty": "उत्पादन आणि वॉरंटी नोंदणी"
      }
    },
    "categories": {
      "grocery": { "hi": "किराना", "mr": "किराणा" },
      "hardware": { "hi": "हार्डवेयर", "mr": "हार्डवेअर" },
      "gift": { "hi": "उपहार", "mr": "भेटवस्तू" },
      "gifts": { "hi": "उपहार", "mr": "भेटवस्तू" },
      "dairy": { "hi": "डेयरी", "mr": "दुग्धजन्य पदार्थ" },
      "fruits": { "hi": "फल", "mr": "फळे" },
      "fresh fruits": { "hi": "ताज़े फल", "mr": "ताजी फळे" },
      "vegetables": { "hi": "सब्ज़ियाँ", "mr": "भाज्या" },
      "fresh vegetables": { "hi": "ताज़ी सब्ज़ियाँ", "mr": "ताज्या भाज्या" },
      "dry fruits": { "hi": "मेवे और ड्राई फ्रूट्स", "mr": "सुकामेवा" },
      "electronics": { "hi": "इलेक्ट्रॉनिक्स", "mr": "इलेक्ट्रॉनिक्स" },
      "fashion": { "hi": "फ़ैशन", "mr": "फॅशन" },
      "medical": { "hi": "चिकित्सा और स्वास्थ्य", "mr": "औषधे आणि आरोग्य" },
      "food": { "hi": "खाद्य सामग्री", "mr": "खाद्यपदार्थ" },
      "snacks": { "hi": "नाश्ता और स्नैक्स", "mr": "स्नॅक्स आणि खाऊ" },
      "beverages": { "hi": "पेय पदार्थ", "mr": "पेये" },
      "personal care": { "hi": "पर्सनल केयर", "mr": "वैयक्तिक निगा" },
      "ai gadgets": { "hi": "AI गैजेट्स", "mr": "AI गॅझेट्स" },
      "smart home devices": { "hi": "स्मार्ट होम डिवाइस", "mr": "स्मार्ट होम डिव्हाइसेस" },
      "ai wearables": { "hi": "AI वियरेबल्स", "mr": "AI वेअरेबल्स" },
      "ai robotics": { "hi": "AI रोबोटिक्स", "mr": "AI रोबोटिक्स" },
      "ai accessories": { "hi": "AI एक्सेसरीज़", "mr": "AI अ‍ॅक्सेसरीज" },
      "ai educational devices": { "hi": "AI शैक्षिक उपकरण", "mr": "AI शैक्षणिक उपकरणे" },
      "smart audio devices": { "hi": "स्मार्ट ऑडियो डिवाइस", "mr": "स्मार्ट ऑडिओ डिव्हाइसेस" },
      "ai productivity gadgets": { "hi": "AI उत्पादकता गैजेट्स", "mr": "AI उत्पादकता गॅझेट्स" },
      "our own ai products": { "hi": "हमारे अपने AI उत्पाद", "mr": "आमची स्वतःची AI उत्पादने" },
      "other brands": { "hi": "अन्य ब्रांड्स", "mr": "इतर ब्रँड्स" }
    },
    "banners": {
      "Apna Market Grand Savings": {
        "hi": "Apna Market महा बचत",
        "mr": "Apna Market महाबचत"
      },
      "Up to 35% off daily Grocery, Hardware tools & curated Gifts": {
        "hi": "दैनिक किराना, हार्डवेयर उपकरण और चुनिंदा उपहारों पर 35% तक की छूट",
        "mr": "दैनंदिन किराणा, हार्डवेअर साधने आणि निवडक भेटवस्तूंवर 35% पर्यंत सूट"
      },
      "UP TO 35% OFF": {
        "hi": "35% तक छूट",
        "mr": "35% पर्यंत सूट"
      },
      "Free Delivery Above ₹499": {
        "hi": "₹499 से ऊपर मुफ्त डिलीवरी",
        "mr": "₹499 वरील ऑर्डरवर मोफत डिलिव्हरी"
      },
      "Pay securely via Razorpay UPI/Cards or Cash on Delivery": {
        "hi": "Razorpay UPI/कार्ड या कैश ऑन डिलीवरी से सुरक्षित भुगतान करें",
        "mr": "Razorpay UPI/कार्ड किंवा कॅश ऑन डिलिव्हरीद्वारे सुरक्षित पेमेंट करा"
      },
      "FREE SHIPPING": {
        "hi": "मुफ्त शिपिंग",
        "mr": "मोफत शिपिंग"
      },
      "Your Chitegaon Market Is Now Online": {
        "hi": "आपका चितेगांव मार्केट अब ऑनलाइन",
        "mr": "तुमचा चितेगाव मार्केट आता ऑनलाइन"
      },
      "Order from Home": {
        "hi": "घर बैठे ऑर्डर करें",
        "mr": "घरबसल्या ऑर्डर करा"
      },
      "Daily Grocery, Hardware & Gifts": {
        "hi": "दैनिक किराना, हार्डवेयर और उपहार",
        "mr": "दैनंदिन किराणा, हार्डवेअर आणि भेटवस्तू"
      },
      "Fresh arrivals, verified quality, fast delivery & Razorpay / COD checkout.": {
        "hi": "ताज़ा उत्पाद, प्रमाणित गुणवत्ता, तेज़ डिलीवरी और Razorpay / COD सुविधा।",
        "mr": "ताजी उत्पादने, प्रमाणित गुणवत्ता, जलद डिलिव्हरी आणि Razorpay / COD सोय."
      },
      "WELCOME TO APNA MARKET": {
        "hi": "APNA MARKET में स्वागत है",
        "mr": "APNA MARKET मध्ये स्वागत आहे"
      },
      "Explore Offers →": {
        "hi": "ऑफर देखें →",
        "mr": "ऑफर्स पहा →"
      },
      "Shop Deals →": {
        "hi": "ऑफर देखें →",
        "mr": "ऑफर्स पहा →"
      }
    },
    "products": {
      "india gate basmati rice 1kg": {
        "hi": "इंडिया गेट बासमती चावल 1kg",
        "mr": "इंडिया गेट बासमती तांदूळ 1kg"
      },
      "tata sampann toor dal 1kg": {
        "hi": "टाटा संपन्न अरहर (तूर) दाल 1kg",
        "mr": "टाटा संपन्न तूर डाळ 1kg"
      },
      "aashirvaad whole wheat atta 5kg": {
        "hi": "आशीर्वाद शुद्ध चक्की आटा 5kg",
        "mr": "आशीर्वाद संपूर्ण गव्हाचे पीठ 5kg"
      },
      "fortune mustard oil 1l": {
        "hi": "फॉर्च्यून सरसों तेल 1L",
        "mr": "फॉर्च्यून मोहरीचे तेल 1L"
      },
      "tata salt vacuum evaporated 1kg": {
        "hi": "टाटा नमक 1kg",
        "mr": "टाटा मीठ 1kg"
      },
      "amul pure cow ghee 500ml": {
        "hi": "अमूल शुद्ध गाय घी 500ml",
        "mr": "अमूल शुद्ध गाईचे तूप 500ml"
      },
      "taj mahal assam tea 250g": {
        "hi": "ताजमहल असम चाय 250g",
        "mr": "ताजमहाल आसाम चहा 250g"
      },
      "nescafe classic coffee 100g": {
        "hi": "नेस्कैफे क्लासिक कॉफ़ी 100g",
        "mr": "नेस्कॅफे क्लासिक कॉफी 100g"
      },
      "organic raw honey 500g": {
        "hi": "ऑर्गेनिक शुद्ध शहद 500g",
        "mr": "सेंद्रिय शुद्ध मध 500g"
      },
      "california roasted almonds 250g": {
        "hi": "कैलिफ़ोर्निया भुने बादाम 250g",
        "mr": "कॅलिफोर्निया भाजलेले बदाम 250g"
      },
      "kashmiri rajma chitra 1kg": {
        "hi": "कश्मीरी चित्रा राजमा 1kg",
        "mr": "काश्मिरी राजमा चित्रा 1kg"
      },
      "turmeric & coriander combo 400g": {
        "hi": "हल्दी और धनिया कॉम्बो 400g",
        "mr": "हळद आणि धणे कॉम्बो 400g"
      },
      "taparia forged claw hammer": {
        "hi": "टपारिया फ़ॉर्ज्ड क्लॉ हैमर (हथौड़ा)",
        "mr": "टपारिया मजबूत क्लॉ हातोडा"
      },
      "8-piece precision screwdriver set": {
        "hi": "8-पीस प्रिसिशन स्क्रूड्राइवर सेट",
        "mr": "8-पीस प्रिसिशन स्क्रूड्रायव्हर संच"
      },
      "heavy duty adjustable wrench 10-inch": {
        "hi": "हेवी ड्यूटी एडजस्टेबल रिंच 10-इंच",
        "mr": "हेवी ड्युटी अ‍ॅडजस्टेबल पाना 10-इंच"
      },
      "3-meter steel measuring tape": {
        "hi": "3-मीटर स्टील मापने का टेप",
        "mr": "3-मीटर स्टील मोजपट्टी टेप"
      },
      "insulated combination plier 8-inch": {
        "hi": "इंसुलेटेड कॉम्बिनेशन प्लायर 8-इंच",
        "mr": "इन्सुलेटेड कॉम्बिनेशन पक्कड 8-इंच"
      },
      "led rechargeable work torch": {
        "hi": "LED रिचार्जेबल वर्क टॉर्च",
        "mr": "LED रिचार्जेबल वर्क टॉर्च"
      },
      "12-socket chrome spanner kit": {
        "hi": "12-सॉकेट क्रोम स्पैनर किट",
        "mr": "12-सॉकेट क्रोम स्पॅनर किट"
      },
      "cordless electric drill driver 12v": {
        "hi": "कॉर्डलेस इलेक्ट्रिक ड्रिल ड्राइवर 12V",
        "mr": "कॉर्डलेस इलेक्ट्रिक ड्रिल ड्रायव्हर 12V"
      },
      "stainless steel padlock 50mm": {
        "hi": "स्टेनलेस स्टील ताला 50mm",
        "mr": "स्टेनलेस स्टील कुलूप 50mm"
      },
      "heavy duty utility knife pack": {
        "hi": "हेवी ड्यूटी यूटिलिटी कटर पैक",
        "mr": "हेवी ड्युटी युटिलिटी कटर पॅक"
      },
      "waterproof extension power strip": {
        "hi": "वॉटरप्रूफ एक्सटेंशन पावर बोर्ड",
        "mr": "वॉटरप्रूफ एक्स्टेंशन पॉवर स्ट्रिप"
      },
      "anti-slip nitrile work gloves": {
        "hi": "एंटी-स्लिप नाइट्राइल सुरक्षा दस्ताने",
        "mr": "अँटी-स्लिप नायट्राइल सुरक्षा हातमोजे"
      },
      "artisan brass diya gift box": {
        "hi": "हस्तनिर्मित पीतल दीया गिफ्ट बॉक्स",
        "mr": "कलात्मक पितळी दिवा गिफ्ट बॉक्स"
      },
      "luxury dry fruit celebration hamper": {
        "hi": "लक्ज़री ड्राई फ्रूट सेलिब्रेशन हैम्पर",
        "mr": "लक्झरी सुकामेवा सेलिब्रेशन हॅम्पर"
      },
      "scented soy candle trio set": {
        "hi": "सुगंधित सोया कैंडल ट्रायो सेट",
        "mr": "सुगंधित सोया मेणबत्ती ट्रायो संच"
      },
      "handcrafted ceramic coffee mug duo": {
        "hi": "हैंडक्राफ्टेड सिरेमिक कॉफ़ी मग जोड़ी",
        "mr": "हस्तनिर्मित सिरॅमिक कॉफी मग जोडी"
      },
      "leatherette executive journal & pen": {
        "hi": "लेदरेट एग्जीक्यूटिव डायरी और पेन सेट",
        "mr": "लेदरेट एक्झिक्युटिव्ह डायरी आणि पेन"
      },
      "festive chocolate truffle assortment": {
        "hi": "उत्सव चॉकलेट ट्रफल गिफ्ट पैक",
        "mr": "सणासुदीचा चॉकलेट ट्रफल गिफ्ट पॅक"
      },
      "indoor lucky bamboo glass planter": {
        "hi": "इंडोर लकी बैम्बू ग्लास प्लांटर",
        "mr": "इनडोअर लकी बांबू काचेचा प्लांटर"
      },
      "printed greeting card & ribbon kit": {
        "hi": "प्रिंटेड ग्रीटिंग कार्ड और रिबन किट",
        "mr": "प्रिंटेड ग्रीटिंग कार्ड आणि रिबन संच"
      },
      "rosewood desk organizer stand": {
        "hi": "शीशम वुड डेस्क ऑर्गनाइज़र स्टैंड",
        "mr": "रोजवूड डेस्क ऑर्गनायझर स्टँड"
      },
      "assorted herbal tea sampler box": {
        "hi": "हर्बल चाय सैंपलर गिफ्ट बॉक्स",
        "mr": "हर्बल चहा सॅम्पलर गिफ्ट बॉक्स"
      },
      "customized metal keychain gift pack": {
        "hi": "कस्टमाइज़्ड मेटल कीचेन गिफ्ट पैक",
        "mr": "कस्टमाइज्ड मेटल किचन गिफ्ट पॅक"
      },
      "miniature musical keepsake box": {
        "hi": "मिनिएचर म्यूज़िकल कीपसेक बॉक्स",
        "mr": "मिनिएचर म्युझिकल कीपसेक बॉक्स"
      },
      "gajar": {
        "hi": "गाजर",
        "mr": "गाजर"
      },
      "tomato": {
        "hi": "टमाटर",
        "mr": "टोमॅटो"
      }
    }
  } /* <I18N_JSON_END> */;

  function normalizeLanguage(lang) {
    const cleaned = String(lang || "").trim().toLowerCase();
    return SUPPORTED_LANGUAGES.includes(cleaned) ? cleaned : DEFAULT_LANGUAGE;
  }

  function getCookie(name) {
    const match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
    return match ? decodeURIComponent(match[2]) : "";
  }

  function getStoredLanguage() {
    try {
      const fromStorage = global.localStorage ? global.localStorage.getItem(STORAGE_KEY) : "";
      if (fromStorage && SUPPORTED_LANGUAGES.includes(fromStorage.toLowerCase())) {
        return fromStorage.toLowerCase();
      }
    } catch (_) {
      // Ignore storage access restriction
    }
    const fromCookie = getCookie(COOKIE_NAME);
    if (fromCookie && SUPPORTED_LANGUAGES.includes(fromCookie.toLowerCase())) {
      return fromCookie.toLowerCase();
    }
    return normalizeLanguage(document.documentElement.lang);
  }

  function saveLanguage(lang) {
    const code = normalizeLanguage(lang);
    try {
      if (global.localStorage) {
        global.localStorage.setItem(STORAGE_KEY, code);
      }
    } catch (_) {
      // Ignore storage access restriction
    }
    document.cookie = COOKIE_NAME + "=" + encodeURIComponent(code) + "; path=/; max-age=31536000; SameSite=Lax";
    return code;
  }

  function t(key, params, lang) {
    const code = normalizeLanguage(lang || global.APNA_CURRENT_LANG || getStoredLanguage());
    const ui = I18N_DATA.ui;
    let text = (ui[code] && ui[code][key]) || (ui.en && ui.en[key]) || key;
    if (params && typeof params === "object") {
      Object.keys(params).forEach(function (k) {
        text = text.replace(new RegExp("\\{" + k + "\\}", "g"), String(params[k]));
      });
    }
    return text;
  }

  function getJsBundle(lang) {
    const code = normalizeLanguage(lang);
    const out = {};
    const enDict = I18N_DATA.ui.en || {};
    const langDict = I18N_DATA.ui[code] || enDict;
    Object.keys(enDict).forEach(function (k) {
      if (k.indexOf("js.") === 0) {
        out[k] = langDict[k] || enDict[k];
      }
    });
    return out;
  }

  function translateCategory(original, lang) {
    const raw = String(original || "");
    const code = normalizeLanguage(lang || global.APNA_CURRENT_LANG);
    if (code === "en" || !raw.trim()) return raw;
    const entry = I18N_DATA.categories[raw.trim().toLowerCase()];
    return (entry && entry[code]) || raw;
  }

  const BANNER_REVERSE_INDEX = (function () {
    const map = {};
    const banners = I18N_DATA.banners || {};
    Object.keys(banners).forEach(function (enKey) {
      const variants = banners[enKey] || {};
      const record = { en: enKey, hi: variants.hi || enKey, mr: variants.mr || enKey };
      [enKey, variants.hi, variants.mr].forEach(function (label) {
        if (label && String(label).trim()) {
          map[String(label).trim().toLowerCase()] = record;
        }
      });
    });
    return map;
  })();

  function translateBanner(original, lang) {
    const raw = String(original || "");
    const trimmed = raw.trim();
    const code = normalizeLanguage(lang || global.APNA_CURRENT_LANG);
    if (!trimmed) return raw;
    const exact = I18N_DATA.banners[trimmed];
    if (exact) {
      return code === "en" ? trimmed : (exact[code] || raw);
    }
    const rev = BANNER_REVERSE_INDEX[trimmed.toLowerCase()];
    if (rev) {
      return rev[code] || raw;
    }
    return raw;
  }

  function translateProductName(original, lang) {
    const raw = String(original || "");
    const code = normalizeLanguage(lang || global.APNA_CURRENT_LANG);
    if (code === "en" || !raw.trim()) return raw;
    const entry = I18N_DATA.products[raw.trim().toLowerCase()];
    return (entry && entry[code]) || raw;
  }

  function translateProductShortDesc(original, productName, lang) {
    const raw = String(original || "");
    const code = normalizeLanguage(lang || global.APNA_CURRENT_LANG);
    if (code === "en" || !raw.trim()) return raw;
    const m = raw.match(/^Authentic (.+) from Apna Market\.$/);
    if (m) {
      const pName = translateProductName(productName || m[1], code);
      return code === "hi"
        ? "Apna Market से असली " + pName + "।"
        : "Apna Market कडील अस्सल " + pName + ".";
    }
    return raw;
  }

  function translateProductDesc(original, productName, categoryName, lang) {
    const raw = String(original || "");
    const code = normalizeLanguage(lang || global.APNA_CURRENT_LANG);
    if (code === "en" || !raw.trim()) return raw;
    const m = raw.match(/^Quality checked (.+) in ([^.]+)\. Fast doorstep delivery\.$/);
    if (m) {
      const pName = translateProductName(productName || m[1], code);
      const cName = translateCategory(categoryName || m[2], code);
      return code === "hi"
        ? cName + " श्रेणी में गुणवत्ता-जाँचा गया " + pName + "। तेज़ होम डिलीवरी।"
        : cName + " श्रेणीतील गुणवत्ता-तपासलेले " + pName + ". जलद घरपोच डिलिव्हरी.";
    }
    return raw;
  }

  function parseParams(attr) {
    if (!attr) return null;
    try {
      return JSON.parse(attr);
    } catch (_) {
      return null;
    }
  }

  function resolveDynamicParams(el, code) {
    const params = parseParams(el.getAttribute("data-i18n-params"));
    if (params && params.category && el.hasAttribute("data-i18n-param-category")) {
      params.category = translateCategory(el.getAttribute("data-i18n-param-category"), code);
    }
    return params;
  }

  function applyTranslations(lang) {
    const code = normalizeLanguage(lang);
    document.documentElement.lang = code;
    global.APNA_CURRENT_LANG = code;
    global.APNA_I18N = getJsBundle(code);

    const select = document.getElementById("lang-select");
    if (select && select.value !== code) {
      select.value = code;
    }

    const body = document.body;
    if (body) {
      const titleKey = body.getAttribute("data-i18n-page-title");
      const titleCat = body.getAttribute("data-i18n-page-title-cat");
      const titleProd = body.getAttribute("data-i18n-page-title-prod");
      const titleSearch = body.getAttribute("data-i18n-page-title-search");
      if (titleSearch) {
        document.title = t("catalog.search_prefix", null, code) + ': "' + titleSearch + '" — Apna Market';
      } else if (titleCat) {
        document.title = translateCategory(titleCat, code) + " — Apna Market";
      } else if (titleProd) {
        document.title = translateProductName(titleProd, code) + " — Apna Market";
      } else if (titleKey) {
        document.title = t(titleKey, null, code);
      }
    }

    document.querySelectorAll("[data-i18n]").forEach(function (el) {
      const key = el.getAttribute("data-i18n");
      const params = resolveDynamicParams(el, code);
      const prefix = el.getAttribute("data-i18n-prefix") || "";
      const suffix = el.getAttribute("data-i18n-suffix") || "";
      el.textContent = prefix + t(key, params, code) + suffix;
    });

    document.querySelectorAll("[data-i18n-label]").forEach(function (el) {
      const key = el.getAttribute("data-i18n-label");
      const strongEl = el.querySelector("strong");
      const preserved = strongEl ? strongEl.textContent : "";
      el.textContent = "";
      el.appendChild(document.createTextNode(t(key, null, code) + " "));
      if (strongEl) {
        const b = document.createElement("strong");
        b.textContent = preserved;
        el.appendChild(b);
      }
    });

    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (el) {
      const key = el.getAttribute("data-i18n-placeholder");
      el.setAttribute("placeholder", t(key, resolveDynamicParams(el, code), code));
    });

    document.querySelectorAll("[data-i18n-title]").forEach(function (el) {
      const key = el.getAttribute("data-i18n-title");
      el.setAttribute("title", t(key, resolveDynamicParams(el, code), code));
    });

    document.querySelectorAll("[data-i18n-aria-label]").forEach(function (el) {
      const key = el.getAttribute("data-i18n-aria-label");
      const params = resolveDynamicParams(el, code);
      if (params && params.name) {
        params.name = translateProductName(params.name, code);
      }
      el.setAttribute("aria-label", t(key, params, code));
    });

    document.querySelectorAll("[data-i18n-category]").forEach(function (el) {
      el.textContent = translateCategory(el.getAttribute("data-i18n-category"), code);
    });

    document.querySelectorAll("[data-i18n-banner]").forEach(function (el) {
      el.textContent = translateBanner(el.getAttribute("data-i18n-banner"), code);
    });

    document.querySelectorAll("[data-i18n-alt]").forEach(function (el) {
      const key = el.getAttribute("data-i18n-alt");
      el.setAttribute("alt", t(key, resolveDynamicParams(el, code), code));
    });

    document.querySelectorAll("[data-i18n-banner-alt]").forEach(function (el) {
      el.setAttribute("alt", translateBanner(el.getAttribute("data-i18n-banner-alt"), code));
    });

    document.querySelectorAll("[data-i18n-product-name]").forEach(function (el) {
      el.textContent = translateProductName(el.getAttribute("data-i18n-product-name"), code);
    });

    document.querySelectorAll("[data-i18n-product-short]").forEach(function (el) {
      el.textContent = translateProductShortDesc(
        el.getAttribute("data-i18n-product-short"),
        el.getAttribute("data-i18n-prod-ref"),
        code
      );
    });

    document.querySelectorAll("[data-i18n-product-desc]").forEach(function (el) {
      el.textContent = translateProductDesc(
        el.getAttribute("data-i18n-product-desc"),
        el.getAttribute("data-i18n-prod-ref"),
        el.getAttribute("data-i18n-cat-ref"),
        code
      );
    });

    document.dispatchEvent(new CustomEvent("apna:language-changed", { detail: { language: code } }));
  }

  global.ApnaI18n = {
    DATA: I18N_DATA,
    SUPPORTED_LANGUAGES: SUPPORTED_LANGUAGES,
    normalizeLanguage: normalizeLanguage,
    getStoredLanguage: getStoredLanguage,
    saveLanguage: saveLanguage,
    t: t,
    getJsBundle: getJsBundle,
    translateCategory: translateCategory,
    translateBanner: translateBanner,
    translateProductName: translateProductName,
    translateProductShortDesc: translateProductShortDesc,
    translateProductDesc: translateProductDesc,
    applyTranslations: applyTranslations,
  };
})(window);
