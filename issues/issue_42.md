# Issue 42: stacked discounts and the zero-dollar fee

Gift credits are fixed dollar amounts. Apply **all** credits to the subtotal,
then clamp at zero. For example, $10 minus $3 and $4 leaves $3; $5 minus $8
leaves $0. Checkout normally adds a $1.50 platform fee, but a customer whose
discounted subtotal is $0 owes nothing. Preserve the existing public API.
