/**
 * Circuit House catalog, built from the electronics product dataset
 * (scripts/import-product-dataset.py -> catalog-dataset.json).
 *
 * Prices, list prices (MRP), ratings and review counts are as recorded in the
 * dataset (Indian listings from around 2023), so the storefront labels prices
 * as reference prices and the assistant never claims they are live.
 * Product photos are the listing photos from the dataset.
 */

import dataset from "./catalog-dataset.json";

type PriceSource = { label: string; url: string; asOf: string };

export type CatalogProduct = {
  id: string;
  name: string;
  brand: string;
  category: "Phones" | "Laptops" | "Tablets" | "Audio" | "Wearables" | "Accessories" | "Cameras" | "Gaming" | "TVs";
  price: number;
  description: string;
  specs: string[];
  image: string | null;
  tags: string[];
  badge: string | null;
  priceSource: PriceSource;
  /** Exact manufacturer product code, used to look up an official photo on Icecat. */
  icecat?: { brand: string; productCode: string };
  /** From the dataset: list price (MRP), real rating and review count, colour variants. */
  listPrice?: number | null;
  datasetRating?: number | null;
  datasetReviews?: number | null;
  colourNames?: string[];
};

type DatasetRow = {
  id: string; name: string; brand: string; category: CatalogProduct["category"]; price: number;
  listPrice: number | null; rating: number | null; reviewCount: number | null; colours: string[];
  description: string; specs: string[]; image: string | null; tags: string[];
};

const SOURCE: PriceSource = { label: "Electronics product dataset", url: "", asOf: "2023 listings" };

export const catalog: CatalogProduct[] = (dataset as DatasetRow[]).map((row) => ({
  id: row.id,
  name: row.name,
  brand: row.brand,
  category: row.category,
  price: row.price,
  description: row.description,
  specs: row.specs,
  image: row.image,
  tags: row.tags,
  badge: null,
  priceSource: SOURCE,
  listPrice: row.listPrice,
  datasetRating: row.rating,
  datasetReviews: row.reviewCount,
  colourNames: row.colours,
}));
