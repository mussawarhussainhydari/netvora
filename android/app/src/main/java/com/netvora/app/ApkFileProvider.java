package com.netvora.app;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.File;
import java.io.FileNotFoundException;

/** Serves only the downloaded update APK from app cache to Android installer. */
public class ApkFileProvider extends ContentProvider {
    @Override public boolean onCreate() { return true; }

    private File apkFile(Uri uri) throws FileNotFoundException {
        File dir = new File(getContext().getCacheDir(), "updates");
        File f = new File(dir, "AinV-Solution.apk");
        try {
            if (!f.getCanonicalPath().startsWith(dir.getCanonicalPath())) throw new FileNotFoundException("bad path");
        } catch (java.io.IOException e) { throw new FileNotFoundException("bad path"); }
        if (!f.exists()) throw new FileNotFoundException("update apk missing");
        return f;
    }

    @Override public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        return ParcelFileDescriptor.open(apkFile(uri), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override public String getType(Uri uri) { return "application/vnd.android.package-archive"; }

    @Override public Cursor query(Uri uri, String[] projection, String selection, String[] args, String sort) {
        MatrixCursor c = new MatrixCursor(new String[]{OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        try { File f = apkFile(uri); c.addRow(new Object[]{f.getName(), f.length()}); } catch (Exception ignored) {}
        return c;
    }

    @Override public Uri insert(Uri uri, ContentValues values) { return null; }
    @Override public int delete(Uri uri, String selection, String[] args) { return 0; }
    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) { return 0; }
}
