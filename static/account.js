const details = document.getElementById("details");
const list = document.getElementById("address-list");
const form = document.getElementById("address-form");
const message = document.getElementById("message");
const title = document.getElementById("form-title");
const saveButton = document.getElementById("save-button");
const cancelButton = document.getElementById("cancel-edit");

let editingId = null;

function showMessage(text, type) {
  message.textContent = text;
  message.className = `alert alert-${type}`;
}

async function api(url, options) {
  const response = await fetch(url, options);
  if (response.status === 401) {
    location.href = "/login";
    throw new Error("Not logged in");
  }
  return response;
}

function stopEditing() {
  editingId = null;
  form.reset();
  title.textContent = "Add an address";
  saveButton.textContent = "Save address";
  cancelButton.classList.add("d-none");
}

function startEditing(address) {
  editingId = address.id;
  for (const name of ["line1", "city", "state", "pincode", "phone"]) {
    form.elements[name].value = address[name];
  }
  form.elements.line2.value = address.line2 || "";
  form.elements.is_default.checked = address.is_default;
  title.textContent = "Edit address";
  saveButton.textContent = "Update address";
  cancelButton.classList.remove("d-none");
  message.className = "alert d-none";
  form.scrollIntoView({ behavior: "smooth" });
}

function addressItem(address) {
  const item = document.createElement("li");
  item.className = "list-group-item d-flex justify-content-between gap-3";

  const text = document.createElement("span");
  const parts = [address.line1, address.line2, address.city, address.state,
                 address.pincode, address.phone];
  text.textContent = parts.filter(Boolean).join(", ") +
    (address.is_default ? " (default)" : "");

  const edit = document.createElement("button");
  edit.type = "button";
  edit.className = "btn btn-sm btn-outline-secondary";
  edit.textContent = "Edit";
  edit.addEventListener("click", () => startEditing(address));

  const remove = document.createElement("button");
  remove.type = "button";
  remove.className = "btn btn-sm btn-outline-danger";
  remove.textContent = "Delete";
  remove.addEventListener("click", async () => {
    if (!confirm("Delete this address?")) return;
    await api(`/profile/addresses/${address.id}`, { method: "DELETE" });
    if (editingId === address.id) stopEditing();
    loadAddresses();
  });

  const buttons = document.createElement("div");
  buttons.className = "d-flex gap-2 align-self-start";
  buttons.append(edit, remove);

  item.append(text, buttons);
  return item;
}

async function loadAddresses() {
  const response = await api("/profile/addresses");
  const addresses = await response.json();
  list.replaceChildren(...addresses.map(addressItem));
  if (addresses.length === 0) {
    const empty = document.createElement("li");
    empty.className = "list-group-item";
    empty.textContent = "No addresses yet. Add one to use at checkout.";
    list.append(empty);
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  data.line2 = data.line2 || null;
  data.is_default = form.elements.is_default.checked;

  const wasEditing = editingId !== null;
  const url = wasEditing ? `/profile/addresses/${editingId}` : "/profile/addresses";

  const response = await api(url, {
    method: wasEditing ? "PUT" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });

  if (response.ok) {
    stopEditing();
    showMessage(wasEditing ? "Address updated." : "Address saved.", "success");
    loadAddresses();
  } else if (response.status === 404) {
    stopEditing();
    showMessage("That address no longer exists.", "danger");
    loadAddresses();
  } else {
    showMessage("Check the address details and try again.", "danger");
  }
});

cancelButton.addEventListener("click", stopEditing);

document.getElementById("logout").addEventListener("click", async () => {
  await fetch("/auth/logout", { method: "POST" });
  location.href = "/login";
});

async function start() {
  const response = await api("/auth/me");
  const user = await response.json();
  details.textContent = `${user.full_name} (${user.email}), ${user.role}`;
  loadAddresses();
}

start();