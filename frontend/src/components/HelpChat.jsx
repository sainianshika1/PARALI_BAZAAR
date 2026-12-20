import { useEffect, useRef, useState } from "react";
import { MessageCircle, Send, ShieldCheck, X } from "lucide-react";
import { api, demo } from "../api";
import { language, t } from "../locale";

const FAQS = [
  {
    id: "sell",
    label: "How to sell my straw?",
    keywords: ["sell", "farmer", "list", "straw", "parali", "bech", "बेच", "ਪਰਾਲੀ"],
    answer:
      "Click 'I'm a farmer', log in with your phone number, and add your crop residue with quantity, asking price, harvest date, and storage condition. Nearby buyers can then send you offers.",
  },
  {
    id: "buy",
    label: "How to buy biomass?",
    keywords: ["buy", "owner", "factory", "industry", "kharid", "खरीद", "ਖਰੀਦ"],
    answer:
      "Click 'I'm an industry owner', log in with your phone number, post what crop and quantity you need, then open 'Find farmers' to compare listings and send a purchase offer.",
  },
  {
    id: "protect",
    label: "How to protect my straw?",
    keywords: [
      "protect",
      "store",
      "storage",
      "fire",
      "burn",
      "rain",
      "safe",
      "bacha",
      "बचा",
      "आग",
      "ਅੱਗ",
    ],
    answer:
      "Keep straw dry and covered under a tarp or shed, away from electrical wires, engines, and open flames. Leave a small clear gap around the pile and try to arrange pickup before your field-clearing deadline.",
    isAdvice: true,
  },
  {
    id: "crops",
    label: "Which crops are supported?",
    keywords: ["crop", "paddy", "rice", "wheat", "maize", "barley", "fasal", "फसल", "ਫ਼ਸਲ"],
    answer:
      "Parali Bazaar currently supports Paddy (Rice), Wheat, Maize, and Barley.",
  },
  {
    id: "login",
    label: "How to log in?",
    keywords: ["login", "otp", "phone", "number", "account", "register", "लॉगिन", "फ़ोन"],
    answer:
      "Enter your 10-digit mobile number to receive a 6-digit OTP. In demo mode, the OTP is shown right on screen so you can test immediately. New users can register from the same screen.",
  },
  {
    id: "commission",
    label: "What is the platform fee?",
    keywords: ["fee", "commission", "charge", "cost", "price", "money", "paisa", "कमीशन", "फीस", "खर्च"],
    answer:
      "The default shared platform fee is 2.5% from the farmer and 2.5% from the buyer (5% total), shown clearly before confirming any order.",
  },
];

function findFaqAnswer(input) {
  const lower = input.toLowerCase();
  return FAQS.find((faq) =>
    faq.keywords.some((word) => lower.includes(word)),
  );
}

export default function HelpChat() {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState([
    {
      from: "bot",
      text: "Hello! Ask a quick question or tap a topic below to get help.",
    },
  ]);
  const endRef = useRef(null);

  useEffect(() => {
    if (open) endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, open]);

  async function askProtectionAdvice(userText) {
    setMessages((prev) => [...prev, { from: "user", text: userText }]);
    setBusy(true);
    try {
      let adviceText = t(
        FAQS.find((f) => f.id === "protect").answer,
      );
      if (!demo) {
        const result = await api.recommend({
          role: "farmer",
          language,
          question: "Give simple practical advice on protecting and storing crop residue safely to prevent burning.",
        });
        const liveText = result?.recommendation ?? result?.advice;
        if (typeof liveText === "string" && liveText.trim()) {
          adviceText = liveText.trim();
        }
      }
      setMessages((prev) => [
        ...prev,
        {
          from: "bot",
          text: adviceText,
          raw: true,
        },
      ]);
    } catch {
      setMessages((prev) => [
        ...prev,
        { from: "bot", text: FAQS.find((f) => f.id === "protect").answer },
      ]);
    } finally {
      setBusy(false);
    }
  }

  function handleFaq(faq) {
    if (faq.isAdvice) {
      askProtectionAdvice(faq.label);
      return;
    }
    setMessages((prev) => [
      ...prev,
      { from: "user", text: faq.label },
      { from: "bot", text: faq.answer },
    ]);
  }

  function handleSend(event) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    const match = findFaqAnswer(text);
    if (match?.isAdvice) {
      askProtectionAdvice(text);
      return;
    }
    setMessages((prev) => [
      ...prev,
      { from: "user", text },
      {
        from: "bot",
        text: match
          ? match.answer
          : "I didn't understand that completely. Please tap one of the quick questions below, or click 'Protect straw advice' for storage and safety tips.",
      },
    ]);
  }

  return (
    <div className="help-chat-root">
      {open && (
        <section
          className="help-chat-panel"
          aria-label={t("Parali Bazaar Help")}
        >
          <header className="help-chat-header">
            <div>
              <strong>{t("Parali Bazaar Help")}</strong>
              <span>{t("Quick answers & straw safety tips")}</span>
            </div>
            <button
              type="button"
              className="help-chat-close"
              aria-label={t("Close")}
              onClick={() => setOpen(false)}
            >
              <X size={18} />
            </button>
          </header>

          <div className="help-chat-body">
            {messages.map((msg, i) => (
              <div
                key={i}
                className={"help-msg " + (msg.from === "user" ? "user" : "bot")}
              >
                {msg.raw ? msg.text : t(msg.text)}
              </div>
            ))}
            {busy && (
              <div className="help-msg bot">{t("Getting advice…")}</div>
            )}
            <div ref={endRef} />
          </div>

          <div className="help-chat-faqs">
            <button
              type="button"
              className="help-faq-chip advice"
              disabled={busy}
              onClick={() =>
                askProtectionAdvice("Get advice on protecting my straw")
              }
            >
              <ShieldCheck size={14} />
              {t("Protect straw advice")}
            </button>
            {FAQS.filter((f) => !f.isAdvice).map((faq) => (
              <button
                key={faq.id}
                type="button"
                className="help-faq-chip"
                onClick={() => handleFaq(faq)}
              >
                {t(faq.label)}
              </button>
            ))}
          </div>

          <form className="help-chat-input" onSubmit={handleSend}>
            <input
              type="text"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder={t("Type your question…")}
              aria-label={t("Type your question…")}
            />
            <button
              type="submit"
              disabled={busy || !draft.trim()}
              aria-label={t("Send")}
            >
              <Send size={16} />
            </button>
          </form>
        </section>
      )}

      <button
        type="button"
        className="help-chat-toggle"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
      >
        {open ? <X size={20} /> : <MessageCircle size={20} />}
        <span>{open ? t("Close") : t("Help")}</span>
      </button>
    </div>
  );
}
