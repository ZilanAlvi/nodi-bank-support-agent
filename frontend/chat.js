const messages = document.getElementById("messages");
const form = document.getElementById("form");
const text = document.getElementById("text");
const send = document.getElementById("send");
const newChat = document.getElementById("new-chat");

let conversationId = null;
let handoffId = null;

function addMessage(kind, content) {
  const box = document.createElement("div");
  box.className = `message ${kind}`;
  box.textContent = content;
  messages.append(box);
  messages.scrollTop = messages.scrollHeight;
  return box;
}

function addLine(box, kind, content) {
  const line = document.createElement("div");
  line.className = kind;
  line.textContent = content;
  box.append(line);
}

function showReply(box, data) {
  box.textContent = data.reply;
  const details = [];
  if (data.citations.length) details.push(`Source: ${data.citations.join(", ")}`);
  if (data.tools_executed.length) details.push(`Bank tools: ${data.tools_executed.join(", ")}`);
  if (data.fallback_used) details.push("Backup model used");
  details.push(`${(data.latency_ms / 1000).toFixed(1)} s`);
  addLine(box, "details", details.join(" · "));
  if (data.handoff && data.handoff.handoff_id !== handoffId) {
    handoffId = data.handoff.handoff_id;
    addLine(box, "handoff", `Human handoff (${data.handoff.reason.replaceAll("_", " ")}): ${data.handoff.summary}`);
  }
}

function showError(box, content) {
  box.textContent = content;
  box.classList.add("error");
}

function setBusy(busy) {
  send.disabled = busy;
  newChat.disabled = busy;
}

async function sendMessage(message) {
  setBusy(true);
  addMessage("customer", message);
  const box = addMessage("agent", "Writing...");
  try {
    const response = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, conversation_id: conversationId }),
    });
    if (response.ok) {
      const data = await response.json();
      conversationId = data.conversation_id;
      showReply(box, data);
    } else if (response.status === 404) {
      conversationId = null;
      showError(box, "This chat has expired. Send your message again to start a new one.");
    } else {
      showError(box, "Something went wrong. Check the terminal where the server is running.");
    }
  } catch {
    showError(box, "The server is not answering. Is it still running?");
  }
  messages.scrollTop = messages.scrollHeight;
  setBusy(false);
  text.focus();
}

function startNewChat() {
  conversationId = null;
  handoffId = null;
  messages.replaceChildren();
  addMessage("agent", "Hello! How can I help you today?");
  text.focus();
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const message = text.value.trim();
  if (!message || send.disabled) return;
  text.value = "";
  sendMessage(message);
});

newChat.addEventListener("click", startNewChat);

startNewChat();
