const form = document.getElementById("login-form");
const message = document.getElementById("message");

function showMessage(text, type) {
  message.textContent = text;
  message.className = `alert alert-${type}`;
}

if (new URLSearchParams(location.search).has("registered")) {
  showMessage("Account created. Log in to continue.", "success");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;

  try {
    const response = await fetch("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(new FormData(form))),
    });

    if (response.ok) {
      location.href = "/account";
    } else if (response.status === 401) {
      showMessage("Wrong email or password.", "danger");
    } else {
      showMessage("Something went wrong. Try again.", "danger");
    }
  } catch {
    showMessage("Can't reach the server. Check your connection.", "danger");
  } finally {
    button.disabled = false;
  }
});