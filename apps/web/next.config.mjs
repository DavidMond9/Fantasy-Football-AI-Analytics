export default {
  async rewrites() {
    const api = process.env.API_URL || "http://127.0.0.1:8000";
    return [{ source: "/api/:path*", destination: api + "/:path*" }];
  },
};
