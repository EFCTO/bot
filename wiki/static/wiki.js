"use strict";

async function checkHealth() {
    const status = document.getElementById("status");
    try {
        const response = await fetch("/health", { cache: "no-store" });
        if (!response.ok) throw new Error("Health check failed");
        const data = await response.json();
        if (data.status !== "online") throw new Error("Unexpected status");
        status.textContent = "● Online";
        status.className = "online";
    } catch {
        status.textContent = "● Offline";
        status.className = "offline";
    }
}

checkHealth();
