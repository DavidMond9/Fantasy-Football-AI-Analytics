import "@fontsource-variable/dm-sans/index.css";
import "@fontsource/barlow-condensed/latin-700.css";
import "./globals.css";
import "./chat.css";

export const metadata = {
  title: "League IQ | Fantasy Football Analytics",
  description: "Ask questions about your Sleeper league and explore the scores, drafts and trades behind each answer.",
};

export default function Layout({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
