const form = document.getElementById("register-form");
const message = document.getElementById("message");

function showMessage(text, type) {
  message.textContent = text;
  message.className = `alert alert-${type}`;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  button.disabled = true;

  try {
    const response = await fetch("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(Object.fromEntries(new FormData(form))),
    });

    if (response.status === 201) {
        location.href = "/login?registered=1";
    } else if (response.status === 409) {
      showMessage("This email is already registered.", "danger");
    } else if (response.status === 422) {
      showMessage("Check your name, email and password.", "danger");
    } else {
      showMessage("Something went wrong. Try again.", "danger");
    }
  } catch {
    showMessage("Can't reach the server. Check your connection.", "danger");
  } finally {
    button.disabled = false;
  }
});