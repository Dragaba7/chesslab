package io.github.dragaba7.chesslab;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** Looks for a newer build on the repository's GitHub releases and offers to download it. */
final class UpdateChecker {
    private static final String LATEST =
            "https://api.github.com/repos/" + BuildConfig.UPDATE_REPO + "/releases/latest";

    private UpdateChecker() {}

    static void check(Activity activity) {
        new Thread(() -> {
            try {
                JSONObject release = new JSONObject(get(LATEST));
                int latest = Integer.parseInt(release.getString("tag_name").replaceAll("\\D", ""));
                if (latest <= BuildConfig.VERSION_CODE) return;
                String apk = null;
                JSONArray assets = release.getJSONArray("assets");
                for (int i = 0; i < assets.length(); i++) {
                    JSONObject asset = assets.getJSONObject(i);
                    if (asset.getString("name").endsWith(".apk")) apk = asset.getString("browser_download_url");
                }
                if (apk == null) return;
                String url = apk;
                String notes = release.optString("body", "").trim();
                activity.runOnUiThread(() -> {
                    if (activity.isFinishing()) return;
                    new AlertDialog.Builder(activity)
                            .setTitle("Chess Lab update")
                            .setMessage("Version " + latest + " is ready (you have " + BuildConfig.VERSION_CODE + ")."
                                    + (notes.isEmpty() ? "" : "\n\n" + notes)
                                    + "\n\nDownload it, then open the file to install.")
                            .setPositiveButton("Download", (d, w) ->
                                    activity.startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))))
                            .setNegativeButton("Later", null)
                            .show();
                });
            } catch (Exception error) {
                Log.i("ChessLab", "Update check skipped: " + error);  // offline or rate limited
            }
        }, "chesslab-update").start();
    }

    private static String get(String address) throws Exception {
        HttpURLConnection connection = (HttpURLConnection) new URL(address).openConnection();
        connection.setConnectTimeout(8000);
        connection.setReadTimeout(8000);
        connection.setRequestProperty("Accept", "application/vnd.github+json");
        try (InputStream in = connection.getInputStream()) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
            return out.toString("UTF-8");
        } finally {
            connection.disconnect();
        }
    }
}
