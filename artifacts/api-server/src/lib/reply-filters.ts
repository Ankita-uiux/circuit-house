import type { ConversationState } from "./conversation-state";

type Filterable = { category: string; price: number; brand: string };

/**
 * Products the model may show for this turn: the requested category, within
 * budget (or the stretch budget), without excluded brands. Unknown category =
 * no product cards yet.
 */
export function allowedProducts<T extends Filterable>(state: ConversationState, products: T[]): T[] {
  if (!state.category) return [];
  const ceiling = state.budget_stretch ?? state.budget_max;
  const excluded = state.brands_exclude.map((brand) => brand.toLowerCase());
  const inCategory = products.filter((product) =>
    product.category === state.category
    && (ceiling === null || product.price <= ceiling)
    && !excluded.some((brand) => product.brand.toLowerCase().includes(brand) || brand.includes(product.brand.toLowerCase())));
  // Asked-for brands narrow the list only when we actually have them.
  const wanted = state.brands_include.map((brand) => brand.toLowerCase());
  const preferred = wanted.length ? inCategory.filter((product) => wanted.some((brand) => product.brand.toLowerCase().includes(brand))) : [];
  return preferred.length ? preferred : inCategory;
}

/** How far over the main budget a product is (shown as "+₹X over budget"), or null. */
export function overBudgetBy(state: ConversationState, price: number): number | null {
  return state.budget_max !== null && price > state.budget_max ? price - state.budget_max : null;
}

const STORES = [
  "Amazon\\.in", "Amazon India", "Amazon", "Flipkart", "Croma", "Reliance Digital", "Vijay Sales", "Tata CLiQ", "Tata Cliq", "JioMart",
  "Snapdeal", "Poorvika", "Sangeetha Mobiles", "Sangeetha", "Myntra", "Meesho", "Paytm Mall", "Shopsy", "Smartprix", "91mobiles",
];
const STORE = `(?:${STORES.join("|")})(?:'s)?`;

/**
 * Removes other stores' names, links and [n] citations from a reply: web
 * results are a data source only, and every product is sold by Circuit House.
 */
export function sanitizeReply(text: string): string {
  return text
    .replace(/\s?\[\d+(?:\s*,\s*\d+)*\]/g, "")
    .replace(/\(?https?:\/\/\S+\)?/g, "")
    .replace(new RegExp(`\\s*\\b(?:on|at|from|via|in|by)\\s+(?:the\\s+)?${STORE}(?:\\s+(?:store|website|site|app|listing|page|sale))?`, "gi"), "")
    .replace(new RegExp(`\\b${STORE}\\b`, "gi"), "other stores")
    .replace(/\s+(?:and|or|,)\s*([.;!?])/g, "$1")
    .replace(/[ \t]+([,.;!?])/g, "$1")
    .replace(/[ \t]{2,}/g, " ")
    .trim();
}

type Rankable = Filterable & { id: string; name: string; specs: string[]; tags: string[]; datasetRating?: number | null; datasetReviews?: number | null };

const STOP_WORDS = new Set(["a", "an", "the", "for", "and", "or", "with", "my", "of", "to", "in", "on", "use", "using", "mostly", "some", "good", "best", "need", "want"]);

/**
 * The few products worth showing the model this turn (the catalog can have
 * hundreds that fit). Ranks by words that match the shopper's use and
 * must-haves, then real ratings and review counts, with a little credit for
 * using more of the budget; keeps at most `perBrand` per brand for variety.
 */
export function shortlistForModel<T extends Rankable>(state: ConversationState, products: T[], limit = 30, perBrand = 6): T[] {
  if (products.length <= limit) return products;
  const words = [state.use_case ?? "", ...state.must_haves].join(" ").toLowerCase().split(/[^a-z0-9+]+/).filter((word) => word.length > 1 && !STOP_WORDS.has(word));
  const ceiling = state.budget_stretch ?? state.budget_max;
  const scored = products.map((product) => {
    const text = `${product.name} ${product.specs.join(" ")} ${product.tags.join(" ")}`.toLowerCase();
    const matches = words.filter((word) => text.includes(word)).length;
    const rating = product.datasetRating ?? 0;
    const popularity = Math.log10((product.datasetReviews ?? 0) + 1);
    const budgetUse = ceiling ? Math.min(1, product.price / ceiling) : 0;
    return { product, score: matches * 3 + rating + popularity * 0.6 + budgetUse * 0.8 };
  }).sort((a, b) => b.score - a.score);
  const perBrandCount = new Map<string, number>();
  const picked: T[] = [];
  for (const { product } of scored) {
    const count = perBrandCount.get(product.brand) ?? 0;
    if (count >= perBrand) continue;
    perBrandCount.set(product.brand, count + 1);
    picked.push(product);
    if (picked.length >= limit) break;
  }
  return picked;
}
