"""Payment integration point.

The payment gateway is added later. When it is ready, replace the body of
`PaymentPage._begin_payment` (app/ui/kiosk.py) to call the gateway and emit
`paid` only after the gateway confirms the payment.
"""
