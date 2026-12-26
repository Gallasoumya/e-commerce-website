const message = document.getElementById("message");
const forgotForm = document.getElementById("forgot-form");
const resetForm = document.getElementById("reset-form");

function showMessage(text, type) {
  message.textContent = text;
  message.className = `alert alert-${type}`;
}

function post(url, data) {
  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

forgotForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const response = await post("/auth/forgot-password", {
    email: forgotForm.elements.email.value,
  });
  const data = await response.json();
  showMessage(response.ok ? data.message : "Enter a valid email.",
              response.ok ? "success" : "danger");
});

resetForm?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const password = resetForm.elements.password.value;
  if (password !== resetForm.elements.confirm.value) {
    showMessage("The passwords don't match.", "danger");
    return;
  }
  const response = await post("/auth/reset-password", {
    token: location.hash.slice(1),
    password,
  });
  if (response.ok) {
    resetForm.reset();
    showMessage("Password changed. You can log in now.", "success");
  } else {
    showMessage("This link is invalid or expired. Request a new one.", "danger");
  }
});