import { BRAND } from "@/config/brand";
import packageInfo from "../../../package.json";

/** The version the shell reports, taken from the package manifest. */
export const APP_VERSION = packageInfo.version;

/** Where this template lives. The sign-in screen links to it. */
export const GITHUB_REPO_URL = BRAND.repoUrl;
