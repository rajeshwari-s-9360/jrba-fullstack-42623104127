// AI-assisted (Gemini), checked by me
"use strict";

const messageEl = document.getElementById("message");
const userPanelEl = document.getElementById("user-panel");
const userInfoEl = document.getElementById("user-info");
const logoutBtn = document.getElementById("logout-btn");
const authFormsEl = document.getElementById("auth-forms");
const loginForm = document.getElementById("login-form");
const registerForm = document.getElementById("register-form");
const courtSelect = document.getElementById("court-select");
const dateInput = document.getElementById("date-input");
const hoursSelect = document.getElementById("hours-select");
const slotsEl = document.getElementById("slots");
const quoteEl = document.getElementById("quote");
const bookBtn = document.getElementById("book-btn");
const myBookingsEl = document.getElementById("my-bookings");

let selectedHour = null;
let currentUser = null;

function showMessage(text, isError) {
    messageEl.textContent = text;
    messageEl.className = isError ? "message error" : "message success";
}

function clearMessage() {
    messageEl.textContent = "";
    messageEl.className = "message hidden";
}

function formatApiError(data, status) {
    if (!data || typeof data !== "object") {
        return "Request failed (" + status + ")";
    }
    const base = data.error || ("Request failed (" + status + ")");
    if (data.details && typeof data.details === "object") {
        const parts = Object.entries(data.details).map(([k, v]) => k + ": " + v);
        if (parts.length > 0) {
            return base + " (" + parts.join("; ") + ")";
        }
    }
    return base;
}

async function apiFetch(url, options) {
    let response;
    try {
        response = await fetch(url, options);
    } catch (_networkErr) {
        throw new Error("Could not reach the server. Please try again.");
    }

    let data = null;
    try {
        data = await response.json();
    } catch (_jsonErr) {
        data = null;
    }

    if (!response.ok) {
        throw new Error(formatApiError(data, response.status));
    }
    return data;
}

function renderAuthState(user) {
    currentUser = user;
    if (user) {
        userInfoEl.textContent = "Logged in as " + user.name + " (" + user.role + ")";
        userPanelEl.classList.remove("hidden");
        authFormsEl.classList.add("hidden");
    } else {
        userInfoEl.textContent = "";
        userPanelEl.classList.add("hidden");
        authFormsEl.classList.remove("hidden");
        myBookingsEl.textContent = "";
    }
}

async function loadCourts() {
    const data = await apiFetch("/api/courts");
    courtSelect.textContent = "";
    for (const court of data.courts) {
        const opt = document.createElement("option");
        opt.value = String(court.id);
        opt.textContent = court.name + " – " + formatRupees(court.price_per_hour) + "/hour";
        courtSelect.appendChild(opt);
    }
}

async function loadQuote() {
    if (selectedHour === null) {
        quoteEl.textContent = "";
        return;
    }
    const url = buildQuoteUrl(courtSelect.value, dateInput.value, selectedHour, hoursSelect.value);
    try {
        const data = await apiFetch(url);
        quoteEl.textContent = quoteSummary(data);
    } catch (err) {
        quoteEl.textContent = err.message;
    }
}

async function loadSlots() {
    const courtId = courtSelect.value;
    const playDate = dateInput.value;
    if (!courtId || !playDate) {
        return;
    }

    selectedHour = null;
    quoteEl.textContent = "";
    slotsEl.textContent = "Loading…";

    try {
        const data = await apiFetch(
            "/api/courts/" + encodeURIComponent(courtId) + "/slots?date=" + encodeURIComponent(playDate)
        );
        slotsEl.textContent = "";
        for (const slot of data.slots) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.dataset.hour = String(slot.hour);
            btn.textContent = slotLabel(slot.hour);
            btn.className = slot.available ? "slot-btn available" : "slot-btn booked";
            btn.disabled = !slot.available;
            btn.addEventListener("click", () => {
                selectedHour = slot.hour;
                for (const other of slotsEl.querySelectorAll(".slot-btn")) {
                    other.classList.remove("selected");
                }
                btn.classList.add("selected");
                loadQuote();
            });
            slotsEl.appendChild(btn);
        }
    } catch (err) {
        slotsEl.textContent = "";
        showMessage(err.message, true);
    }
}

async function loadMyBookings() {
    if (!currentUser) {
        myBookingsEl.textContent = "";
        return;
    }
    try {
        const data = await apiFetch("/api/bookings/mine");
        myBookingsEl.textContent = "";
        if (data.bookings.length === 0) {
            const emptyLi = document.createElement("li");
            emptyLi.textContent = "No bookings yet.";
            myBookingsEl.appendChild(emptyLi);
            return;
        }
        for (const b of data.bookings) {
            const li = document.createElement("li");
            li.dataset.id = String(b.id);

            const summary = document.createElement("span");
            summary.textContent =
                "#" + b.id + " " + b.court_name + ", " + b.play_date + ", " +
                slotLabel(b.start_hour) + " (" + b.hours + " h) – " +
                formatRupees(b.amount) + " – " + b.status;
            li.appendChild(summary);

            if (b.status === "booked") {
                const cancelBtn = document.createElement("button");
                cancelBtn.type = "button";
                cancelBtn.className = "cancel-btn";
                cancelBtn.textContent = "Cancel";
                cancelBtn.addEventListener("click", async () => {
                    try {
                        await apiFetch("/api/bookings/" + b.id + "/cancel", { method: "POST" });
                        showMessage("Booking #" + b.id + " cancelled.", false);
                        await Promise.all([loadSlots(), loadMyBookings()]);
                    } catch (err) {
                        showMessage(err.message, true);
                    }
                });
                li.appendChild(cancelBtn);
            }
            myBookingsEl.appendChild(li);
        }
    } catch (err) {
        showMessage(err.message, true);
    }
}

async function checkAuthOnLoad() {
    try {
        const data = await apiFetch("/api/auth/me");
        renderAuthState(data.user);
        await loadMyBookings();
    } catch (_err) {
        renderAuthState(null);
    }
}

loginForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearMessage();
    const email = document.getElementById("login-email").value;
    const password = document.getElementById("login-password").value;

    try {
        const data = await apiFetch("/api/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password }),
        });
        document.getElementById("login-password").value = "";
        renderAuthState(data.user);
        showMessage("Welcome back, " + data.user.name + "!", false);
        await loadMyBookings();
    } catch (err) {
        showMessage(err.message, true);
    }
});

registerForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    clearMessage();
    const name = document.getElementById("reg-name").value;
    const email = document.getElementById("reg-email").value;
    const password = document.getElementById("reg-password").value;

    try {
        const data = await apiFetch("/api/auth/register", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name, email, password }),
        });
        document.getElementById("reg-password").value = "";
        renderAuthState(data.user);
        showMessage("Registered and logged in as " + data.user.name + ".", false);
        await loadMyBookings();
    } catch (err) {
        showMessage(err.message, true);
    }
});

logoutBtn.addEventListener("click", async () => {
    clearMessage();
    try {
        await apiFetch("/api/auth/logout", { method: "POST" });
        renderAuthState(null);
        showMessage("Logged out.", false);
    } catch (err) {
        showMessage(err.message, true);
    }
});

bookBtn.addEventListener("click", async () => {
    clearMessage();
    if (selectedHour === null) {
        showMessage("Please select an available slot first.", true);
        return;
    }

    try {
        const booking = await apiFetch("/api/bookings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                court_id: Number(courtSelect.value),
                date: dateInput.value,
                start_hour: selectedHour,
                hours: Number(hoursSelect.value),
            }),
        });
        showMessage(
            "Booked! Booking #" + booking.id + " – " + formatRupees(booking.amount),
            false
        );
        await Promise.all([loadSlots(), loadMyBookings()]);
    } catch (err) {
        showMessage(err.message, true);
    }
});

courtSelect.addEventListener("change", loadSlots);
dateInput.addEventListener("change", loadSlots);
hoursSelect.addEventListener("change", loadQuote);

async function initPage() {
    dateInput.value = todayISO();
    try {
        await loadCourts();
        await Promise.all([loadSlots(), checkAuthOnLoad()]);
    } catch (err) {
        showMessage(err.message, true);
    }
}

initPage();
