/** Theme constants shared by the server layout and the client ThemeProvider. */

export type Theme = 'light' | 'dark'

/** localStorage key for the user's light/dark choice. */
export const THEME_STORAGE_KEY = 'app-theme'

/**
 * Runs before the page is shown (app/layout.tsx) so a dark-theme user never sees
 * a white flash. Uses the saved choice, otherwise the operating-system setting.
 */
export const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem('${THEME_STORAGE_KEY}');if(t!=='light'&&t!=='dark'){t=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}document.documentElement.dataset.theme=t}catch(e){document.documentElement.dataset.theme='light'}})()`
