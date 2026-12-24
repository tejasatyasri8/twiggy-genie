import crypto from "node:crypto";

export type StricterDiet = "jain" | "veg" | "eggetarian";

export interface SessionConstraints {
  sessionDiet?: StricterDiet;
  sessionAllergens: string[];
}

export interface GenieHeaderInput {
  turnId: string;
  userConfirmed: boolean;
  sessionDiet?: string | null;
  sessionAllergens?: string[];
}

interface MessageLike {
  role?: string;
  content?: unknown;
  parts?: unknown;
}

const DIET_STRICTNESS: Record<StricterDiet, number> = {
  eggetarian: 1,
  veg: 2,
  jain: 3,
};

const NEGATION_OR_HESITATION_PATTERN =
  /\b(?:no|nope|nah|not|never|don't|dont|do\s+not|didn't|didnt|won't|wont|can't|cant|cannot|cancel|wait|stop|hold|maybe|later|actually|change|swap|replace|remove|instead|but|however|unless|if|modify|edit|add|update)\b/i;

const EXPLICIT_AFFIRMATIVE_PATTERNS: RegExp[] = [
  /^(?:yes|yeah|yep|yup|sure|ok|okay|confirm|confirmed|proceed|haan|ha|ji)(?:\s+(?:please|thanks|thank\s+you|go\s+ahead|confirm|confirmed|proceed|(?:please\s+)?place\s+(?:it|the\s+order|my\s+order)|(?:please\s+)?order\s+it|(?:please\s+)?do\s+it|ok|okay|yes|yeah|yep|sure))?$/,
  /^(?:yes|yeah|yep|yup|sure|ok|okay|haan|ha|ji)\s+(?:i\s+)?confirm\s+(?:placing\s+)?(?:it|this\s+order|the\s+order|my\s+order)(?:\s+over\s+(?:₹|rs\.?|inr)?\s*[\d,]+)?(?:\s+please)?$/,
  /^(?:please\s+)?(?:go\s+ahead|place\s+it|place\s+(?:the|my)\s+order|confirm\s+(?:it|the\s+order|my\s+order|order)|proceed(?:\s+with\s+(?:the|my)\s+order)?|looks?\s+good|sounds?\s+good|do\s+it)(?:\s+(?:please|thanks|thank\s+you|yes|yeah|ok|okay))?$/,
  /^(?:yes|yeah|yep|ok|okay|sure|haan|ha)\s+(?:looks?\s+good|sounds?\s+good)(?:\s+(?:go\s+ahead|place\s+(?:it|the\s+order)|confirm|proceed))?$/,
];

const ALLERGEN_PATTERNS: Array<{ pattern: RegExp; canonical: string[] }> = [
  {
    pattern:
      /\b(?:no|without|avoid|skip|exclude|allergic\s+to|allergy\s+to|intolerant\s+to|free\s+of)\s+(?:any\s+)?(?:tree\s+nuts?|almonds?|cashews?|walnuts?|pistachios?|hazelnuts?|pecans?)\b|\b(?:tree[\s-]?nut|nut)[\s-]?free\b/i,
    canonical: ["tree_nut"],
  },
  {
    pattern:
      /\b(?:no|without|avoid|skip|exclude|allergic\s+to|allergy\s+to|intolerant\s+to|free\s+of)\s+(?:any\s+)?(?:peanuts?|groundnuts?)\b|\bpeanut[\s-]?free\b/i,
    canonical: ["peanut"],
  },
  {
    pattern:
      /\b(?:no|without|avoid|skip|exclude|allergic\s+to|allergy\s+to|intolerant\s+to|free\s+of)\s+(?:any\s+)?nuts\b/i,
    canonical: ["peanut", "tree_nut"],
  },
  {
    pattern:
      /\b(?:no|without|avoid|skip|exclude|allergic\s+to|allergy\s+to|intolerant\s+to|free\s+of)\s+(?:any\s+)?(?:dairy|milk|lactose|butter|ghee|cream|cheese|paneer)\b|\b(?:dairy|lactose)[\s-]?free\b/i,
    canonical: ["dairy"],
  },
  {
    pattern:
      /\b(?:no|without|avoid|skip|exclude|allergic\s+to|allergy\s+to|intolerant\s+to|free\s+of)\s+(?:any\s+)?(?:gluten|wheat)\b|\bgluten[\s-]?free\b/i,
    canonical: ["gluten"],
  },
  {
    pattern:
      /\b(?:no|without|avoid|skip|exclude|allergic\s+to|allergy\s+to|intolerant\s+to|free\s+of)\s+(?:any\s+)?(?:soy|soya|soybean|tofu)\b|\bsoy[\s-]?free\b/i,
    canonical: ["soy"],
  },
  {
    pattern:
      /\b(?:no|without|avoid|skip|exclude|allergic\s+to|allergy\s+to|intolerant\s+to|free\s+of)\s+(?:any\s+)?(?:shellfish|shrimp|prawns?|crab|lobster)\b|\bshellfish[\s-]?free\b/i,
    canonical: ["shellfish"],
  },
  {
    pattern:
      /\b(?:no|without|avoid|skip|exclude|allergic\s+to|allergy\s+to|intolerant\s+to|free\s+of)\s+(?:any\s+)?eggs?\b|\begg[\s-]?free\b/i,
    canonical: ["egg"],
  },
];

const JAIN_DIET_PATTERN =
  /\b(?:i\s+am\s+jain|i'?m\s+jain|strictly\s+jain|jain\s+only|pure\s+jain|jain\s+food|jain\s+diet|make\s+it\s+jain)\b/i;

const VEG_DIET_PATTERN =
  /\b(?:i\s+am\s+(?:veg|vegetarian)|i'?m\s+(?:veg|vegetarian)|strictly\s+(?:veg|vegetarian)|(?:veg|vegetarian)\s+only|pure\s+veg|veg\s+food|vegetarian\s+food|no\s+meat|meat[\s-]?free)\b/i;

const EGGETARIAN_DIET_PATTERN =
  /\b(?:i\s+am\s+eggetarian|i'?m\s+eggetarian|strictly\s+eggetarian|eggetarian\s+only)\b/i;

/**
 * Generates a fresh server-side UUIDv4 turn identifier for every HTTP request.
 */
export function generateTurnId(): string {
  return crypto.randomUUID();
}

/**
 * Extracts raw text from either a ModelMessage (`content`) or a UIMessage (`parts`).
 */
export function extractMessageText(message: MessageLike | null | undefined): string {
  if (!message || typeof message !== "object") return "";

  if (typeof message.content === "string") {
    return message.content;
  }

  if (Array.isArray(message.parts)) {
    const texts: string[] = [];
    for (const part of message.parts) {
      if (
        part &&
        typeof part === "object" &&
        (part as { type?: unknown }).type === "text" &&
        typeof (part as { text?: unknown }).text === "string"
      ) {
        texts.push((part as { text: string }).text);
      }
    }
    if (texts.length > 0) return texts.join(" ");
  }

  if (Array.isArray(message.content)) {
    const texts: string[] = [];
    for (const part of message.content) {
      if (typeof part === "string") {
        texts.push(part);
      } else if (
        part &&
        typeof part === "object" &&
        (part as { type?: unknown }).type === "text" &&
        typeof (part as { text?: unknown }).text === "string"
      ) {
        texts.push((part as { text: string }).text);
      }
    }
    return texts.join(" ");
  }

  return "";
}

/**
 * Returns the raw text of the latest `role === "user"` message in the conversation.
 */
export function extractLatestUserText(messages: ReadonlyArray<MessageLike>): string {
  for (let i = messages.length - 1; i >= 0; i--) {
    const msg = messages[i];
    if (msg && msg.role === "user") {
      return extractMessageText(msg);
    }
  }
  return "";
}

/**
 * Closed-form deterministic affirmative matcher operating strictly on the raw
 * latest user message. Never trusts assistant messages, tool outputs, or LLM flags.
 */
export function isExplicitAffirmative(
  latestUserText: string | null | undefined
): boolean {
  if (!latestUserText || typeof latestUserText !== "string") {
    return false;
  }

  const trimmed = latestUserText.trim();
  if (!trimmed || trimmed.length > 80) {
    return false;
  }

  // Reject any question or conditional hesitation.
  if (trimmed.includes("?")) {
    return false;
  }

  // Reject negations, edit verbs, or hesitation tokens.
  if (NEGATION_OR_HESITATION_PATTERN.test(trimmed)) {
    return false;
  }

  // Normalize punctuation (preserve digits in amounts like ₹2,000)
  const normalized = trimmed
    .toLowerCase()
    .replace(/(\d),(\d)/g, "$1$2")
    .replace(/[!.,;:()\[\]"']+/g, " ")
    .replace(/\s+/g, " ")
    .trim();

  if (!normalized) {
    return false;
  }

  const words = normalized.split(" ");
  if (words.length > 10) {
    return false;
  }

  return EXPLICIT_AFFIRMATIVE_PATTERNS.some((pattern) =>
    pattern.test(normalized)
  );
}

function tightenDiet(
  current: StricterDiet | undefined,
  candidate: StricterDiet
): StricterDiet {
  if (!current) return candidate;
  return DIET_STRICTNESS[candidate] > DIET_STRICTNESS[current]
    ? candidate
    : current;
}

/**
 * Extracts stricter-only session diet and allergen constraints strictly from
 * `role === "user"` messages. Ignores assistant, tool, and system messages.
 */
export function extractSessionConstraints(
  messages: ReadonlyArray<MessageLike>
): SessionConstraints {
  let sessionDiet: StricterDiet | undefined;
  const allergenSet = new Set<string>();

  for (const message of messages) {
    if (!message || message.role !== "user") {
      continue;
    }

    const text = extractMessageText(message);
    if (!text.trim()) {
      continue;
    }

    // Check diet tightening (never relaxes to nonveg)
    if (JAIN_DIET_PATTERN.test(text)) {
      sessionDiet = tightenDiet(sessionDiet, "jain");
    } else if (VEG_DIET_PATTERN.test(text)) {
      sessionDiet = tightenDiet(sessionDiet, "veg");
    } else if (EGGETARIAN_DIET_PATTERN.test(text)) {
      sessionDiet = tightenDiet(sessionDiet, "eggetarian");
    }

    // Skip negated allergy declarations like "not allergic to dairy"
    const sanitizedForAllergens = text.replace(
      /\bnot\s+allergic\s+to\s+(?:any\s+)?(?:tree\s+nuts?|peanuts?|groundnuts?|nuts?|dairy|milk|lactose|butter|ghee|cream|cheese|paneer|gluten|wheat|soy|soya|soybean|tofu|shellfish|shrimp|prawns?|crab|lobster|eggs?)\b/gi,
      " "
    );

    for (const { pattern, canonical } of ALLERGEN_PATTERNS) {
      if (pattern.test(sanitizedForAllergens)) {
        for (const item of canonical) {
          allergenSet.add(item);
        }
      }
    }
  }

  return {
    ...(sessionDiet ? { sessionDiet } : {}),
    sessionAllergens: Array.from(allergenSet).sort(),
  };
}

/**
 * Builds trusted X-Genie-* headers forwarded to the remote MCP server.
 * The backend validates `X-Genie-Internal-Auth` via constant-time HMAC compare.
 */
export function buildGenieHeaders(input: GenieHeaderInput): Record<string, string> {
  const headers: Record<string, string> = {
    "X-Genie-Turn-Id": input.turnId,
    "X-Genie-User-Confirmed": input.userConfirmed ? "true" : "false",
  };

  const secret = process.env.GENIE_INTERNAL_AUTH_SECRET?.trim();
  if (secret) {
    headers["X-Genie-Internal-Auth"] = secret;
  }

  if (input.sessionDiet && input.sessionDiet.trim()) {
    headers["X-Genie-Session-Diet"] = input.sessionDiet.trim().toLowerCase();
  }

  if (input.sessionAllergens && input.sessionAllergens.length > 0) {
    const cleaned = input.sessionAllergens
      .map((a) => a.trim().toLowerCase())
      .filter(Boolean);
    if (cleaned.length > 0) {
      headers["X-Genie-Session-Allergens"] = Array.from(new Set(cleaned)).join(",");
    }
  }

  return headers;
}
