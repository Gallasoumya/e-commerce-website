(async () => {
  let user = null;
  let cartCount = 0;
  try {
    const me = await fetch("/auth/me");
    if (me.ok) user = await me.json();
    if (user) {
      const cart = await fetch("/api/cart");
      if (cart.ok) cartCount = (await cart.json()).item_count;
    }
  } catch {}

  function link(text, href, cls = "text-white") {
    const a = document.createElement("a");
    a.href = href;
    a.className = cls + " text-decoration-none";
    a.textContent = text;
    return a;
  }

  const nav = document.createElement("nav");
  nav.className = "navbar navbar-dark bg-dark mb-4";
  const box = document.createElement("div");
  box.className = "container d-flex flex-wrap justify-content-between align-items-center gap-2";

  const left = document.createElement("div");
  left.className = "d-flex flex-wrap align-items-center gap-3";
  const brand = link("My Store", "/shop", "navbar-brand text-white");
  left.append(brand, link("Shop", "/shop"), link("Wishlist", "/wishlist"), link("Orders", "/orders"));

  const cartLink = link("Cart", "/cart");
  if (cartCount > 0) {
    const badge = document.createElement("span");
    badge.className = "badge text-bg-light ms-1";
    badge.textContent = cartCount;
    cartLink.append(badge);
  }
  left.append(cartLink);

  const right = document.createElement("div");
  right.className = "d-flex flex-wrap align-items-center gap-3";
  if (user) {
    const hello = document.createElement("span");
    hello.className = "text-white-50";
    hello.textContent = user.full_name;
    right.append(hello);
    if (user.role === "admin") right.append(link("Admin", "/admin", "text-warning"));
    right.append(link("Account", "/account"));
    const out = document.createElement("button");
    out.className = "btn btn-sm btn-outline-light";
    out.textContent = "Log out";
    out.onclick = async () => {
      await fetch("/auth/logout", { method: "POST" });
      location.href = "/login";
    };
    right.append(out);
  } else {
    right.append(link("Log in", "/login"), link("Register", "/register"));
  }

  box.append(left, right);
  nav.append(box);

  // remove the old menus only now, right before adding the new one
  document.querySelectorAll("header.site-header, nav.navbar").forEach((n) => n.remove());
  document.body.prepend(nav);
  
  const footer = document.createElement("footer");
  footer.className = "container py-4 mt-5 border-top text-center small";
  const links = [
    ["Contact", "/policies/contact"],
    ["Terms", "/policies/terms"],
    ["Privacy", "/policies/privacy"],
    ["Refunds", "/policies/refunds"],
    ["Shipping", "/policies/shipping"],
  ];
  links.forEach(([label, href], i) => {
    if (i) footer.append(" · ");
    const a = document.createElement("a");
    a.href = href;
    a.textContent = label;
    a.className = "text-muted text-decoration-none";
    footer.append(a);
  });
  document.body.append(footer);
})();