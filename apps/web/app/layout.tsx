import "./globals.css";
import "./chat.css";

export const metadata = { title: "League IQ | Fantasy Football Analytics" };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
