package __PKG__;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.webkit.*;
import java.io.IOException;
import java.util.ArrayList;

public class MainActivity extends Activity {
    static final String START = __START__;
    static final String HOST = __HOST__;
    static final boolean BACKGROUND = __BACKGROUND__, AWAKE = __AWAKE__;
    static MainActivity current; // dipakai tombol "Hentikan" di notifikasi
    WebView web;
    PermissionRequest webReq;
    GeolocationPermissions.Callback geoCb;
    String geoOrigin;
    ValueCallback<Uri[]> fileCb;

    boolean trusted(Uri u) { return "https".equals(u.getScheme()) && HOST.equals(u.getHost()); }
    boolean has(String p) { return checkSelfPermission(p) == PackageManager.PERMISSION_GRANTED; }
    boolean declared(String p) {
        try {
            String[] all = getPackageManager().getPackageInfo(getPackageName(),
                PackageManager.GET_PERMISSIONS).requestedPermissions;
            if (all != null) for (String s : all) if (s.equals(p)) return true;
        } catch (PackageManager.NameNotFoundException e) { }
        return false;
    }

    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        current = this;
        // Jika izin latar belakang aktif, halaman tetap dianggap terlihat agar skripnya terus berjalan
        web = new WebView(this) {
            @Override protected void onWindowVisibilityChanged(int v) {
                super.onWindowVisibilityChanged(BACKGROUND ? android.view.View.VISIBLE : v);
            }
        };
        if (BACKGROUND && android.os.Build.VERSION.SDK_INT >= 26)
            web.setRendererPriorityPolicy(WebView.RENDERER_PRIORITY_IMPORTANT, false);
        web.setBackgroundColor(BG);
        setContentView(web);
        showSplash();
        if (splash == null) holdIcon(!missing().isEmpty() || (needAllFiles() && unseen("all_files"))
            || (needBattery() && unseen("battery"))); // tanpa splash pilihan: layar ikon ditahan
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setGeolocationEnabled(true);
        s.setAllowFileAccess(false);

        web.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView v, String url) { pageReady(); }
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                Uri u = r.getUrl();
                if (!"__LOCAL__".equals(u.getHost())) return null;
                String path = u.getPath().substring(1);
                if (path.isEmpty() || path.endsWith("/")) path += "index.html";
                String ext = path.substring(path.lastIndexOf('.') + 1).toLowerCase(java.util.Locale.ROOT);
                String mime = ext.equals("js") || ext.equals("mjs") ? "text/javascript"
                    : MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
                try { return new WebResourceResponse(mime, "UTF-8", getAssets().open(path)); }
                catch (IOException e) { return null; }
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                if (trusted(r.getUrl())) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, r.getUrl())); } catch (Exception e) { }
                return true;
            }
        });

        web.setWebChromeClient(new WebChromeClient() {
            @Override public void onPermissionRequest(PermissionRequest r) {
                if (!trusted(r.getOrigin())) { r.deny(); return; }
                ArrayList<String> need = new ArrayList<>();
                for (String res : r.getResources()) {
                    String p = res.equals(PermissionRequest.RESOURCE_VIDEO_CAPTURE) ? Manifest.permission.CAMERA
                        : res.equals(PermissionRequest.RESOURCE_AUDIO_CAPTURE) ? Manifest.permission.RECORD_AUDIO : null;
                    if (p != null && declared(p) && !has(p)) need.add(p);
                }
                webReq = r;
                if (need.isEmpty()) grantWeb();
                else requestPermissions(need.toArray(new String[0]), 1);
            }
            @Override public void onGeolocationPermissionsShowPrompt(String o, GeolocationPermissions.Callback c) {
                String p = Manifest.permission.ACCESS_FINE_LOCATION;
                if (!trusted(Uri.parse(o)) || !declared(p)) { c.invoke(o, false, false); return; }
                if (has(p) || has(Manifest.permission.ACCESS_COARSE_LOCATION)) { c.invoke(o, true, false); return; }
                geoCb = c; geoOrigin = o;
                requestPermissions(new String[]{p, Manifest.permission.ACCESS_COARSE_LOCATION}, 2);
            }
            @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams fp) {
                if (fileCb != null) fileCb.onReceiveValue(null);
                fileCb = cb;
                chooser = fp.createIntent();
                ArrayList<String> need = new ArrayList<>();
                for (String p : missing())
                    if (p.contains("READ_MEDIA") || p.endsWith("STORAGE")) need.add(p);
                if (need.isEmpty()) openChooser();
                else requestPermissions(need.toArray(new String[0]), 5);
                return true;
            }
        });
        if (AWAKE)
            getWindow().addFlags(android.view.WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        // Website baru dibuka setelah setiap pertanyaan izin dijawab (Izinkan atau Tolak)
        ArrayList<String> ask = missing();
        if (ask.isEmpty()) askSpecial();
        else requestPermissions(ask.toArray(new String[0]), 4);
    }

    boolean unseen(String key) { return !getPreferences(MODE_PRIVATE).getBoolean(key, false); }

    boolean needBattery() {
        return BACKGROUND && !((android.os.PowerManager) getSystemService(POWER_SERVICE))
            .isIgnoringBatteryOptimizations(getPackageName());
    }

    // Akses semua file dan hemat baterai memakai layar tersendiri, ditanyakan sekali
    boolean askScreen(String key, String action, int code) {
        if (!unseen(key)) return false;
        getPreferences(MODE_PRIVATE).edit().putBoolean(key, true).apply();
        try {
            startActivityForResult(new Intent(action, Uri.parse("package:" + getPackageName())), code);
            return true;
        } catch (Exception e) { return false; }
    }

    void askSpecial() {
        if (needAllFiles()
                && askScreen("all_files", "android.settings.MANAGE_APP_ALL_FILES_ACCESS_PERMISSION", 7)) return;
        if (needBattery()
                && askScreen("battery", "android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS", 6)) return;
        start();
    }

    // Izin terpilih yang belum diberikan, hanya yang memang ada di versi Android ini
    ArrayList<String> missing() {
        int v = android.os.Build.VERSION.SDK_INT;
        String[][] all = {{"CAMERA", "24", "99"}, {"RECORD_AUDIO", "24", "99"},
            {"ACCESS_FINE_LOCATION", "24", "99"}, {"ACCESS_COARSE_LOCATION", "24", "99"},
            {"POST_NOTIFICATIONS", "33", "99"}, {"READ_MEDIA_IMAGES", "33", "99"},
            {"READ_MEDIA_VIDEO", "33", "99"}, {"READ_MEDIA_AUDIO", "33", "99"},
            {"READ_EXTERNAL_STORAGE", "24", "32"}, {"WRITE_EXTERNAL_STORAGE", "24", "29"},
            {"BLUETOOTH_CONNECT", "31", "99"}};
        ArrayList<String> out = new ArrayList<>();
        for (String[] e : all) {
            String p = "android.permission." + e[0];
            if (v >= Integer.parseInt(e[1]) && v <= Integer.parseInt(e[2]) && declared(p) && !has(p)) out.add(p);
        }
        // Lokasi perkiraan sudah cukup
        if (has(Manifest.permission.ACCESS_COARSE_LOCATION)) out.remove(Manifest.permission.ACCESS_FINE_LOCATION);
        return out;
    }

    boolean needAllFiles() {
        if (android.os.Build.VERSION.SDK_INT < 30 || !declared("android.permission.MANAGE_EXTERNAL_STORAGE")) return false;
        try {
            return !(Boolean) android.os.Environment.class.getMethod("isExternalStorageManager").invoke(null);
        } catch (Exception e) { return false; }
    }

    // Izin ditolak permanen: tawarkan Pengaturan, aplikasi tetap bisa dipakai
    void explain(String feature) {
        new android.app.AlertDialog.Builder(this)
            .setTitle("Izin " + feature + " belum aktif")
            .setMessage("Aktifkan izin " + feature + " di Pengaturan untuk memakai fitur ini.")
            .setNegativeButton("Nanti", null)
            .setPositiveButton("Buka Pengaturan", new android.content.DialogInterface.OnClickListener() {
                public void onClick(android.content.DialogInterface d, int which) {
                    openSettings("android.settings.APPLICATION_DETAILS_SETTINGS");
                }
            }).show();
    }

    boolean blocked(String p) { return declared(p) && !has(p) && !shouldShowRequestPermissionRationale(p); }

    android.content.Intent chooser;

    void openChooser() {
        if (fileCb == null || chooser == null) return;
        try { startActivityForResult(chooser, 3); }
        catch (Exception e) { fileCb.onReceiveValue(null); fileCb = null; }
    }

    void openSettings(String action) {
        try { startActivity(new Intent(action, Uri.parse("package:" + getPackageName()))); }
        catch (Exception e) { /* perangkat tidak menyediakan layar ini */ }
    }

    void grantWeb() {
        ArrayList<String> ok = new ArrayList<>();
        for (String res : webReq.getResources()) {
            if (res.equals(PermissionRequest.RESOURCE_VIDEO_CAPTURE) && has(Manifest.permission.CAMERA)) ok.add(res);
            if (res.equals(PermissionRequest.RESOURCE_AUDIO_CAPTURE) && has(Manifest.permission.RECORD_AUDIO)) ok.add(res);
        }
        if (ok.isEmpty()) webReq.deny(); else webReq.grant(ok.toArray(new String[0]));
        webReq = null;
    }

    @Override public void onRequestPermissionsResult(int code, String[] p, int[] r) {
        if (code == 4) askSpecial(); // diizinkan atau ditolak, lanjut
        if (code == 5) openChooser(); // diizinkan atau tidak, pemilih file tetap terbuka
        if (code == 1 && webReq != null) {
            boolean camera = false, mic = false;
            for (String res : webReq.getResources()) {
                if (res.equals(PermissionRequest.RESOURCE_VIDEO_CAPTURE)) camera = blocked(Manifest.permission.CAMERA);
                if (res.equals(PermissionRequest.RESOURCE_AUDIO_CAPTURE)) mic = blocked(Manifest.permission.RECORD_AUDIO);
            }
            grantWeb();
            if (camera) explain("Kamera"); else if (mic) explain("Mikrofon");
        }
        if (code == 2 && geoCb != null) {
            geoCb.invoke(geoOrigin, has(Manifest.permission.ACCESS_FINE_LOCATION)
                || has(Manifest.permission.ACCESS_COARSE_LOCATION), false);
            geoCb = null;
            if (!has(Manifest.permission.ACCESS_COARSE_LOCATION)
                    && blocked(Manifest.permission.ACCESS_FINE_LOCATION)) explain("Lokasi");
        }
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        if (code == 6 || code == 7) askSpecial();
        if (code == 3 && fileCb != null) {
            fileCb.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
            fileCb = null;
        }
    }

    // Splash layar penuh tampil 2-3 detik (sesuai kesiapan website), sudah termasuk efek memudar
    static final int SPLASH_MIN_MS = 2000, SPLASH_MAX_MS = 3000, FADE_MS = 300;
    long splashStart;
    boolean fading;
    android.view.View splash, loadingBar;
    WebView intro; // splash HTML
    boolean started, splashReady, counting, pageDone;
    Integer appOrientation; // orientasi aplikasi, dikembalikan setelah splash foto

    // Foto atau halaman HTML, hanya jika dipilih saat APK dibuat
    void showSplash() {
        if (exists("w2a_splash.html")) {
            intro = new WebView(this);
            WebSettings s = intro.getSettings();
            s.setJavaScriptEnabled(true);
            s.setUseWideViewPort(true);
            s.setLoadWithOverviewMode(true); // halaman lebar 1080 dikecilkan pas ke layar
            intro.setBackgroundColor(BG);
            intro.setVerticalScrollBarEnabled(false);
            intro.setHorizontalScrollBarEnabled(false);
            intro.setWebViewClient(new WebViewClient() {
                @Override public void onPageFinished(WebView v, String url) { readySplash(); }
            });
            splash = intro;
        } else {
            try (java.io.InputStream in = getAssets().open("w2a_splash.jpg")) {
                android.graphics.Bitmap photo = android.graphics.BitmapFactory.decodeStream(in);
                if (photo == null) return;
                android.widget.ImageView image = new android.widget.ImageView(this);
                image.setImageBitmap(photo);
                // Seluruh foto mengisi seluruh layar: tanpa potong, tanpa zoom, tanpa ruang kosong
                image.setScaleType(android.widget.ImageView.ScaleType.FIT_XY);
                // Foto 1080 x 1920 selalu ditampilkan tegak
                appOrientation = getRequestedOrientation();
                setRequestedOrientation(android.content.pm.ActivityInfo.SCREEN_ORIENTATION_PORTRAIT);
                splash = image;
                splashReady = true;
            } catch (IOException e) { return; }
        }
        splash.setClickable(true);
        fullScreen(true);
        addContentView(splash, new android.view.ViewGroup.LayoutParams(-1, -1));
    }

    boolean exists(String name) {
        try (java.io.InputStream in = getAssets().open(name)) { return true; }
        catch (IOException e) { return false; }
    }

    // Bilah status dan navigasi disembunyikan selama splash
    void fullScreen(boolean on) {
        if (android.os.Build.VERSION.SDK_INT >= 28) {
            android.view.WindowManager.LayoutParams lp = getWindow().getAttributes();
            lp.layoutInDisplayCutoutMode = on ? 1 : 0; // pakai juga area poni kamera
            getWindow().setAttributes(lp);
        }
        getWindow().getDecorView().setSystemUiVisibility(on
            ? android.view.View.SYSTEM_UI_FLAG_FULLSCREEN
                | android.view.View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                | android.view.View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | android.view.View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | android.view.View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                | android.view.View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
            : barFlags());
    }

    // Warna latar mengikuti splash; latar terang memakai ikon bilah yang gelap
    static final int BG = __BG__;

    int barFlags() {
        boolean light = 0.299 * ((BG >> 16) & 255) + 0.587 * ((BG >> 8) & 255) + 0.114 * (BG & 255) > 150;
        return light ? 0x2000 | 0x10 : 0; // LIGHT_STATUS_BAR | LIGHT_NAVIGATION_BAR
    }

    void start() {
        if (started) return;
        started = true;
        if (BACKGROUND) keepRunning();
        web.loadUrl(START); // website dimuat di belakang splash
        if (holding) web.postDelayed(new Runnable() {
            public void run() { releaseIcon(); }
        }, HOLD_MAX_MS); // jaringan sangat lambat: jangan tertahan selamanya
        if (intro == null) { countSplash(); return; }
        intro.loadUrl("file:///android_asset/w2a_splash.html");
        intro.postDelayed(new Runnable() {
            public void run() { readySplash(); }
        }, 1500); // cadangan jika halaman splash tidak melapor selesai
    }

    void readySplash() {
        splashReady = true;
        countSplash();
    }

    // Hitungan baru berjalan saat splash benar-benar terlihat, bukan di balik dialog izin
    void countSplash() {
        if (splash == null || counting || !started || !splashReady || !hasWindowFocus()) return;
        counting = true;
        splash.postDelayed(new Runnable() {
            public void run() { fadeSplash(); }
        }, SPLASH_MAX_MS - FADE_MS); // batas paling lama
        splashStart = android.os.SystemClock.uptimeMillis();
        splash.postDelayed(new Runnable() {
            public void run() { if (pageDone) fadeSplash(); }
        }, SPLASH_MIN_MS - FADE_MS); // website sudah siap: langsung masuk
    }

    @Override public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus) countSplash();
    }

    void fadeSplash() {
        if (splash == null || fading) return;
        fading = true;
        final android.view.View view = splash;
        if (!pageDone) showLoading(); // website lambat: garis pemuatan tipis, bukan layar kosong
        view.animate().alpha(0f).setDuration(FADE_MS)
            .setInterpolator(new android.view.animation.AccelerateDecelerateInterpolator());
        // Dilepas lewat pewaktu sendiri: durasi tetap terjaga walau animasi perangkat dimatikan
        view.postDelayed(new Runnable() {
            public void run() {
                ((android.view.ViewGroup) view.getParent()).removeView(view);
                if (view instanceof WebView) ((WebView) view).destroy();
                splash = null;
                intro = null;
                fullScreen(false);
                if (appOrientation != null) setRequestedOrientation(appOrientation);
            }
        }, FADE_MS);
    }

    static final int HOLD_MAX_MS = 10000, PAINT_MS = 300;
    boolean holding;
    android.view.View iconCover; // pengganti layar ikon untuk Android 11 ke bawah

    // Layar ikon tetap tampil sampai website siap, tanpa jeda layar polos
    void holdIcon(boolean useCover) {
        holding = true;
        if (!useCover && android.os.Build.VERSION.SDK_INT >= 31) {
            // Android 12+: layar ikon bawaan sistem tidak dilepas selama belum ada gambar pertama
            final android.view.View root = findViewById(android.R.id.content);
            root.getViewTreeObserver().addOnPreDrawListener(new android.view.ViewTreeObserver.OnPreDrawListener() {
                @Override public boolean onPreDraw() {
                    if (holding) return false;
                    root.getViewTreeObserver().removeOnPreDrawListener(this);
                    return true;
                }
            });
            return;
        }
        android.widget.FrameLayout cover = new android.widget.FrameLayout(this);
        cover.setBackgroundColor(BG);
        cover.setClickable(true);
        android.widget.ImageView icon = new android.widget.ImageView(this);
        icon.setImageDrawable(getApplicationInfo().loadIcon(getPackageManager()));
        int size = Math.round(160 * getResources().getDisplayMetrics().density);
        cover.addView(icon, new android.widget.FrameLayout.LayoutParams(size, size, android.view.Gravity.CENTER));
        addContentView(cover, new android.view.ViewGroup.LayoutParams(-1, -1));
        iconCover = cover;
    }

    void releaseIcon() {
        if (!holding) return;
        holding = false;
        if (iconCover != null) {
            ((android.view.ViewGroup) iconCover.getParent()).removeView(iconCover);
            iconCover = null;
        } else findViewById(android.R.id.content).invalidate();
    }

    void showLoading() {
        android.widget.ProgressBar bar = new android.widget.ProgressBar(this, null,
                android.R.attr.progressBarStyleHorizontal);
        bar.setIndeterminate(true);
        int height = Math.round(4 * getResources().getDisplayMetrics().density);
        addContentView(bar, new android.view.ViewGroup.LayoutParams(-1, height));
        loadingBar = bar;
    }

    void pageReady() {
        pageDone = true;
        if (holding) web.postDelayed(new Runnable() {
            public void run() { releaseIcon(); }
        }, PAINT_MS); // beri waktu halaman tergambar
        if (counting && android.os.SystemClock.uptimeMillis() - splashStart >= SPLASH_MIN_MS - FADE_MS) fadeSplash();
        if (loadingBar != null) loadingBar.setVisibility(android.view.View.GONE);
    }

    @Override public void onBackPressed() {
        if (holding) { super.onBackPressed(); return; }
        if (splash != null) return; // tombol kembali diabaikan selama splash
        if (web.canGoBack()) web.goBack();
        else if (BACKGROUND) moveTaskToBack(true); // diperkecil, bukan ditutup
        else super.onBackPressed();
    }

    // Layanan latar depan
    void keepRunning() {
        Intent service = new Intent(this, KeepAlive.class);
        try {
            if (android.os.Build.VERSION.SDK_INT >= 26) startForegroundService(service);
            else startService(service);
        } catch (Exception e) { /* perangkat membatasi layanan */ }
    }

    @Override protected void onDestroy() {
        if (current == this) {
            current = null;
            if (BACKGROUND) stopService(new Intent(this, KeepAlive.class));
        }
        super.onDestroy();
    }

    public static class KeepAlive extends android.app.Service {
        static final String STOP = "w2a.STOP", CHANNEL = "w2a_background";
        android.os.PowerManager.WakeLock lock;

        @Override public android.os.IBinder onBind(Intent i) { return null; }

        @Override public int onStartCommand(Intent i, int flags, int id) {
            if (i != null && STOP.equals(i.getAction())) {
                if (current != null) current.finishAndRemoveTask();
                stopSelf();
                return START_NOT_STICKY;
            }
            android.app.Notification.Builder n;
            if (android.os.Build.VERSION.SDK_INT >= 26) {
                getSystemService(android.app.NotificationManager.class).createNotificationChannel(
                    new android.app.NotificationChannel(CHANNEL, "Berjalan di latar belakang",
                        android.app.NotificationManager.IMPORTANCE_LOW));
                n = new android.app.Notification.Builder(this, CHANNEL);
            } else n = new android.app.Notification.Builder(this);
            int immutable = android.app.PendingIntent.FLAG_IMMUTABLE;
            n.setSmallIcon(android.R.drawable.stat_notify_sync_noanim)
                .setContentTitle(getApplicationInfo().loadLabel(getPackageManager()))
                .setContentText("Aktif di latar belakang")
                .setOngoing(true)
                .setShowWhen(false)
                .setContentIntent(android.app.PendingIntent.getActivity(this, 0,
                    getPackageManager().getLaunchIntentForPackage(getPackageName()), immutable))
                .addAction(new android.app.Notification.Action.Builder((android.graphics.drawable.Icon) null,
                    "Hentikan", android.app.PendingIntent.getService(this, 1,
                        new Intent(this, KeepAlive.class).setAction(STOP), immutable)).build());
            if (android.os.Build.VERSION.SDK_INT >= 34)
                startForeground(1, n.build(), android.content.pm.ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
            else startForeground(1, n.build());
            if (lock == null) { // CPU tetap bekerja saat layar mati
                lock = ((android.os.PowerManager) getSystemService(POWER_SERVICE))
                    .newWakeLock(android.os.PowerManager.PARTIAL_WAKE_LOCK, "w2a:background");
                lock.acquire();
            }
            return START_NOT_STICKY;
        }

        @Override public void onTaskRemoved(Intent root) { stopSelf(); }

        @Override public void onDestroy() {
            if (lock != null && lock.isHeld()) lock.release();
            super.onDestroy();
        }
    }
}
