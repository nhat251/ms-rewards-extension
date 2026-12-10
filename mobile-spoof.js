(() => {
  if (window.outerWidth > 500) return;

  const mobileUA =
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36 EdgA/131.0.2903.87";

  const defineGetter = (obj, prop, getter) => {
    try {
      Object.defineProperty(obj, prop, { get: getter, configurable: true });
    } catch {}
  };

  defineGetter(Navigator.prototype, "userAgent", () => mobileUA);
  defineGetter(Navigator.prototype, "platform", () => "Linux armv81");
  defineGetter(Navigator.prototype, "maxTouchPoints", () => 5);

  const brands = [
    { brand: "Microsoft Edge", version: "131" },
    { brand: "Chromium", version: "131" },
    { brand: "Not_A Brand", version: "24" }
  ];

  const fullVersionList = [
    { brand: "Microsoft Edge", version: "131.0.2903.87" },
    { brand: "Chromium", version: "131.0.6778.108" },
    { brand: "Not_A Brand", version: "24.0.0.0" }
  ];

  const userAgentData = {
    brands,
    mobile: true,
    platform: "Android",
    getHighEntropyValues: async (hints) => {
      const result = { brands, mobile: true, platform: "Android" };
      const entropyMap = {
        architecture: "",
        bitness: "",
        fullVersionList,
        model: "Pixel 8",
        platformVersion: "14.0.0",
        uaFullVersion: "131.0.2903.87",
        wow64: false
      };
      for (const hint of hints || []) {
        if (hint in entropyMap) {
          result[hint] = entropyMap[hint];
        }
      }
      return result;
    },
    toJSON() {
      return { brands, mobile: true, platform: "Android" };
    }
  };

  defineGetter(Navigator.prototype, "userAgentData", () => userAgentData);
})();
