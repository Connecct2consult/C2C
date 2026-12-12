export const THEME_STORAGE_KEY = "c2c-theme";

/** Runs before first paint to apply a saved dark preference (light is the default, spec Part 4.1).
 *  Lives outside the "use client" module so the server layout receives the actual string. */
export const themeInitScript = `try{if(localStorage.getItem("${THEME_STORAGE_KEY}")==="dark")document.documentElement.classList.add("dark")}catch(e){}`;
