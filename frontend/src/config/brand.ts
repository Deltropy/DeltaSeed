/**
 * Centralized brand configuration for DeltaSeed.
 *
 * Edit this file first when adapting DeltaSeed into your own SaaS product.
 */
export interface BrandConfig {
  /** Product name shown in the sidebar, page titles, and metadata. */
  name: string;
  /** Path to the brand mark image under `frontend/public/`. */
  logoSrc: string;
  /** Authenticated landing route when clicking the brand logo. */
  homeRoute: string;
  /** Repository or product homepage URL shown on the sign-in / About views. */
  repoUrl: string;
  /** Prefix for localStorage keys (e.g. sidebar collapse state). */
  storagePrefix: string;
}

export const BRAND: BrandConfig = {
  name: "DeltaSeed",
  logoSrc: "/deltaseed-logo.png",
  homeRoute: "/overview",
  repoUrl: "https://github.com/DeltaRAG-Studio/DeltaSeed",
  storagePrefix: "deltaseed",
};
