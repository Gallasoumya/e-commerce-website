function loadCheckout() {
  return new Promise((resolve, reject) => {
    if (window.Razorpay) return resolve();
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.onload = resolve;
    script.onerror = () => reject(new Error("Could not load the payment window."));
    document.head.append(script);
  });
}

// say(text) shows a message to the customer. Resolves true if the payment worked.
async function startPayment(orderId, say) {
  say("Opening the payment window...");

  const res = await fetch("/api/payments/create", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ order_id: orderId }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    say(typeof data.detail === "string" ? data.detail : "Could not start the payment.");
    return false;
  }

  try {
    await loadCheckout();
  } catch (e) {
    say(e.message);
    return false;
  }

  return new Promise((resolve) => {
    let finished = false;

    const rzp = new window.Razorpay({
      key: data.key_id,
      amount: data.amount,
      currency: data.currency,
      name: "My Store",
      description: "Order #" + data.order_id,
      order_id: data.razorpay_order_id,
      prefill: { name: data.name, email: data.email },
      handler: async (r) => {
        finished = true;
        say("Confirming your payment...");
        try {
          const v = await fetch("/api/payments/verify", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              razorpay_order_id: r.razorpay_order_id,
              razorpay_payment_id: r.razorpay_payment_id,
              razorpay_signature: r.razorpay_signature,
            }),
          });
          const vd = await v.json().catch(() => ({}));
          if (v.ok) {
            say("Payment received! Taking you to your order...");
            location.href = "/orders/" + orderId;
            resolve(true);
          } else {
            say(typeof vd.detail === "string" ? vd.detail : "We could not confirm the payment yet. Please check My Orders in a minute.");
            resolve(false);
          }
        } catch {
          say("We could not reach the server. Please check My Orders in a minute.");
          resolve(false);
        }
      },
      modal: {
        ondismiss: () => {
          if (finished) return;
          say("Payment cancelled. Your order is held for 30 minutes. You can pay from My Orders.");
          resolve(false);
        },
      },
    });

    rzp.on("payment.failed", (resp) => {
      say("Payment failed: " + resp.error.description + ". You can try again from My Orders.");
    });
    rzp.open();
  });
}