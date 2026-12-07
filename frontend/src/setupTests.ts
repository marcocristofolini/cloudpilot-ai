import "@testing-library/jest-dom/vitest";
import { beforeEach } from "vitest";
import i18n from "./i18n";

// Tests run in English unless a test switches language itself.
beforeEach(async () => {
  localStorage.clear();
  await i18n.changeLanguage("en");
});
