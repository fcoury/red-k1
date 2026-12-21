// GTK owns input methods, menus and the display connection. The backing
// surface contains only painted rows. K1 owns every document and selection.
#include "window.h"
#include <gtk/gtk.h>
#include <string.h>

enum { KEY = 1, TEXT, PASTE, MOUSE, MENU, OPEN, CLOSE, REFRESH };
enum { INSET = 6 };

static struct {
    GtkWidget *window, *canvas;
    GtkIMContext *ime;
    gboolean composing, filtered_composition;
    GtkAccelGroup *shortcuts;
    PangoLayout *layout;
    PangoFontDescription *font;
    cairo_surface_t *surface;
    cairo_t *cr;
    GQueue pending;
    RKInput *last;
    char *destination, *marked;
    int point, pitch, line, width, height, scale;
    int cx, cy, bar, visible;
    uint32_t paper, accent;
    double scroll;
} view;

static void free_input(RKInput *e) {
    if (!e) return;
    g_free((void *)e->text);
    g_free(e);
}

static void enqueue(RKInput event) {
    RKInput *tail = g_queue_peek_tail(&view.pending);
    if (tail && tail->type == event.type &&
        (event.type == REFRESH || (event.type == MOUSE && event.button == 32 && tail->button == 32))) {
        *tail = event;
        return;
    }
    if (view.pending.length >= 1024 || event.length > 16777216) return;
    RKInput *copy = g_new(RKInput, 1);
    *copy = event;
    if (event.text) copy->text = g_strndup(event.text, event.length);
    g_queue_push_tail(&view.pending, copy);
}

static void push(int type, const char *text) {
    enqueue((RKInput){.type = type, .text = text, .length = text ? (int64_t)strlen(text) : 0});
}

static void color(cairo_t *cr, uint32_t rgb, double opacity) {
    cairo_set_source_rgba(cr, ((rgb >> 16) & 255) / 255., ((rgb >> 8) & 255) / 255.,
                          (rgb & 255) / 255., opacity);
}

static void resize_font(int point) {
    view.point = CLAMP(point, 9, 44);
    pango_font_description_set_absolute_size(view.font, view.point * PANGO_SCALE);
    pango_font_description_set_weight(view.font, PANGO_WEIGHT_NORMAL);
    pango_font_description_set_style(view.font, PANGO_STYLE_NORMAL);
    pango_layout_set_font_description(view.layout, view.font);
    pango_layout_set_text(view.layout, "M", 1);
    pango_layout_get_pixel_size(view.layout, &view.pitch, &view.line);
    view.pitch = MAX(1, view.pitch);
    view.line = MAX(1, view.line) + 2;
    view.width = 0;
    push(REFRESH, NULL);
}

static void free_surface(void) {
    if (view.cr) cairo_destroy(view.cr);
    if (view.surface) cairo_surface_destroy(view.surface);
    view.cr = NULL;
    view.surface = NULL;
}

static void ensure_surface(void) {
    int width = gtk_widget_get_allocated_width(view.canvas);
    int height = gtk_widget_get_allocated_height(view.canvas);
    int scale = gtk_widget_get_scale_factor(view.canvas);
    if (width == view.width && height == view.height && scale == view.scale) return;
    free_surface();
    view.width = width;
    view.height = height;
    view.scale = scale;
    view.surface = cairo_image_surface_create(CAIRO_FORMAT_RGB24, width * scale, height * scale);
    cairo_surface_set_device_scale(view.surface, scale, scale);
    view.cr = cairo_create(view.surface);
    color(view.cr, view.paper, 1);
    cairo_paint(view.cr);
}

static GdkRectangle caret(void) {
    return (GdkRectangle){INSET + view.cx * view.pitch, INSET + view.cy * view.line,
                          view.bar ? 2 : view.pitch, view.line};
}

static gboolean paint(GtkWidget *widget, cairo_t *cr, gpointer user) {
    (void)widget;
    (void)user;
    color(cr, view.paper, 1);
    cairo_paint(cr);
    if (view.surface) {
        cairo_set_source_surface(cr, view.surface, 0, 0);
        cairo_paint(cr);
    }
    GdkRectangle r = caret();
    if (view.visible) {
        color(cr, view.accent, view.bar ? 1 : .48);
        cairo_rectangle(cr, r.x, r.y, r.width, r.height);
        cairo_fill(cr);
    }
    if (view.marked && *view.marked) {
        int width, height;
        pango_layout_set_text(view.layout, view.marked, -1);
        pango_layout_get_pixel_size(view.layout, &width, &height);
        color(cr, view.paper, 1);
        cairo_rectangle(cr, r.x, r.y, width, height + 2);
        cairo_fill(cr);
        color(cr, view.accent, 1);
        cairo_move_to(cr, r.x, r.y + 1);
        pango_cairo_show_layout(cr, view.layout);
        cairo_rectangle(cr, r.x, r.y + height + 1, width, 1);
        cairo_fill(cr);
    }
    return TRUE;
}

int rk_gui_icons(void) {
    pango_layout_set_text(view.layout, "󰈙", -1);
    return pango_layout_get_unknown_glyphs_count(view.layout) == 0;
}

void rk_gui_size(int64_t *cols, int64_t *rows) {
    ensure_surface();
    *cols = MAX(1, (view.width - 2 * INSET) / view.pitch);
    *rows = MAX(1, (view.height - 2 * INSET) / view.line);
}

void rk_gui_frame(int64_t rows, uint32_t paper, uint32_t accent, int light, const char *title) {
    (void)rows;
    if (paper != view.paper) {
        g_object_set(gtk_settings_get_default(), "gtk-application-prefer-dark-theme", !light, NULL);
        view.paper = paper;
        color(view.cr, paper, 1);
        cairo_paint(view.cr);
    }
    view.accent = accent;
    if (g_strcmp0(gtk_window_get_title(GTK_WINDOW(view.window)), title))
        gtk_window_set_title(GTK_WINDOW(view.window), title);
}

void rk_gui_run(int64_t x, int64_t y, int64_t width, uint32_t fg, uint32_t bg,
                int face, const void *data, size_t n) {
    if (!view.cr || n > G_MAXINT) return;
    double left = INSET + x * view.pitch, top = INSET + y * view.line;
    cairo_save(view.cr);
    cairo_rectangle(view.cr, left, top, width * view.pitch, view.line);
    cairo_clip(view.cr);
    color(view.cr, bg, 1);
    cairo_paint(view.cr);
    int separator = rk_powerline(data, n);
    if (separator) {
        double right = left + view.pitch;
        double start = separator < 3 ? left : right;
        double point = separator < 3 ? right : left;
        color(view.cr, fg, 1);
        cairo_move_to(view.cr, start, top);
        cairo_line_to(view.cr, point, top + view.line * .5);
        cairo_line_to(view.cr, start, top + view.line);
        if (separator & 1) cairo_fill(view.cr);
        else {
            cairo_set_line_width(view.cr, 1.5);
            cairo_stroke(view.cr);
        }
    } else if (n > 0) {
        pango_font_description_set_weight(view.font, (face & RK_BOLD) ? PANGO_WEIGHT_BOLD : PANGO_WEIGHT_NORMAL);
        pango_font_description_set_style(view.font, (face & RK_ITALIC) ? PANGO_STYLE_ITALIC : PANGO_STYLE_NORMAL);
        pango_layout_set_font_description(view.layout, view.font);
        pango_layout_set_text(view.layout, data, (int)n);
        color(view.cr, fg, 1);
        cairo_move_to(view.cr, left, top + 1);
        pango_cairo_show_layout(view.cr, view.layout);
        if (face & RK_UNDERLINE) {
            cairo_rectangle(view.cr, left, top + view.line - 2, width * view.pitch, 1);
            cairo_fill(view.cr);
        }
    }
    cairo_restore(view.cr);
}

void rk_gui_cursor(int64_t x, int64_t y, int bar, int visible) {
    view.cx = (int)x;
    view.cy = (int)y;
    view.bar = bar;
    view.visible = visible;
    GdkRectangle r = caret();
    gtk_im_context_set_cursor_location(view.ime, &r);
    gtk_widget_queue_draw(view.canvas);
}

static void composition(GtkIMContext *im, gpointer active) {
    (void)im;
    view.composing = active != NULL;
}

static void commit(GtkIMContext *im, char *text, gpointer user) {
    (void)im;
    (void)user;
    if (*text) push(view.composing || view.filtered_composition ? RK_IME_COMMIT : TEXT, text);
}

// GTK also uses the commit signal for ordinary keys. A preedit may end
// during filtering, immediately before its final text arrives.
static gboolean filter_input(GdkEventKey *key) {
    view.filtered_composition = view.composing;
    gboolean used = gtk_im_context_filter_keypress(view.ime, key);
    view.filtered_composition = FALSE;
    return used;
}

static void preedit(GtkIMContext *im, gpointer user) {
    (void)user;
    g_free(view.marked);
    gtk_im_context_get_preedit_string(im, &view.marked, NULL, NULL);
    gtk_widget_queue_draw(view.canvas);
}

static gboolean focus(GtkWidget *widget, GdkEventFocus *event, gpointer user) {
    (void)widget;
    (void)user;
    if (event->in) gtk_im_context_focus_in(view.ime);
    else gtk_im_context_focus_out(view.ime);
    return FALSE;
}

static const char *special(guint key) {
    switch (key) {
    case GDK_KEY_Escape: return "Esc";
    case GDK_KEY_Return: case GDK_KEY_KP_Enter: return "Enter";
    case GDK_KEY_Tab: case GDK_KEY_ISO_Left_Tab: return "Tab";
    case GDK_KEY_BackSpace: return "BS";
    case GDK_KEY_Delete: case GDK_KEY_KP_Delete: return "Delete";
    case GDK_KEY_Left: case GDK_KEY_KP_Left: return "Left";
    case GDK_KEY_Right: case GDK_KEY_KP_Right: return "Right";
    case GDK_KEY_Up: case GDK_KEY_KP_Up: return "Up";
    case GDK_KEY_Down: case GDK_KEY_KP_Down: return "Down";
    case GDK_KEY_Home: case GDK_KEY_KP_Home: return "Home";
    case GDK_KEY_End: case GDK_KEY_KP_End: return "End";
    case GDK_KEY_Page_Up: case GDK_KEY_KP_Page_Up: return "PageUp";
    case GDK_KEY_Page_Down: case GDK_KEY_KP_Page_Down: return "PageDown";
    default: return NULL;
    }
}

static gboolean keyboard(GtkWidget *widget, GdkEventKey *e, gpointer user) {
    (void)widget;
    (void)user;
    if (e->type == GDK_KEY_RELEASE) return filter_input(e);
    if (e->is_modifier) return FALSE;
    if (e->state & GDK_CONTROL_MASK && gtk_window_activate_key(GTK_WINDOW(view.window), e))
        return TRUE;
    gboolean ctrl = (e->state & GDK_CONTROL_MASK) != 0;
    gboolean alt = (e->state & GDK_MOD1_MASK) != 0;
    const char *key = special(e->keyval);
    char name[16] = {0};
    if (e->keyval >= GDK_KEY_F1 && e->keyval <= GDK_KEY_F35) {
        g_snprintf(name, sizeof(name), "F%u", e->keyval - GDK_KEY_F1 + 1);
        key = name;
    }
    if ((view.marked && *view.marked) || (!key && !ctrl && !alt)) {
        if (filter_input(e)) return TRUE;
    }
    if (key || ctrl || alt) {
        char code[48];
        gboolean shift = key && (e->state & GDK_SHIFT_MASK);
        if (!key) {
            gunichar cp = gdk_keyval_to_unicode(gdk_keyval_to_lower(e->keyval));
            if (!cp) return FALSE;
            g_unichar_to_utf8(cp, name);
            key = cp == ' ' ? "Space" : name;
        }
        g_snprintf(code, sizeof(code), "<%s%s%s%s>", ctrl ? "C-" : "", alt ? "A-" : "",
                   shift ? "S-" : "", key);
        push(KEY, code);
        return TRUE;
    }
    gunichar cp = gdk_keyval_to_unicode(e->keyval);
    if (!cp) return FALSE;
    g_unichar_to_utf8(cp, name);
    push(TEXT, name);
    return TRUE;
}

static void mouse(double x, double y, int button, int released, guint state) {
    button |= rk_mouse_modifiers(state & GDK_SHIFT_MASK, state & GDK_MOD1_MASK, state & GDK_CONTROL_MASK);
    int col = MAX(0, ((int)x - INSET) / view.pitch);
    int row = MAX(0, ((int)y - INSET) / view.line);
    enqueue((RKInput){.type = MOUSE, .x = col, .y = row, .button = button, .release = released});
}

static gboolean pointer(GtkWidget *w, GdkEvent *e, gpointer user) {
    (void)user;
    switch (e->type) {
    case GDK_BUTTON_PRESS: case GDK_BUTTON_RELEASE:
        gtk_widget_grab_focus(w);
        mouse(e->button.x, e->button.y, (int)e->button.button - 1, e->type == GDK_BUTTON_RELEASE, e->button.state);
        return TRUE;
    case GDK_MOTION_NOTIFY:
        if (e->motion.state & GDK_BUTTON1_MASK) mouse(e->motion.x, e->motion.y, 32, 0, e->motion.state);
        return TRUE;
    case GDK_SCROLL:
        if (e->scroll.direction == GDK_SCROLL_SMOOTH) view.scroll += e->scroll.delta_y;
        else if (e->scroll.direction == GDK_SCROLL_UP) view.scroll -= 1;
        else if (e->scroll.direction == GDK_SCROLL_DOWN) view.scroll += 1;
        view.scroll = CLAMP(view.scroll, -32, 32);
        while (view.scroll <= -1 || view.scroll >= 1) {
            mouse(e->scroll.x, e->scroll.y, view.scroll < 0 ? 64 : 65, 0, e->scroll.state);
            view.scroll += view.scroll < 0 ? 1 : -1;
        }
        return TRUE;
    default: return FALSE;
    }
}

static void resized(GtkWidget *w, GtkAllocation *a, gpointer user) {
    (void)w;
    (void)user;
    if (a->width != view.width || a->height != view.height) push(REFRESH, NULL);
}

static gboolean request_close(GtkWidget *w, GdkEvent *event, gpointer user) {
    (void)w;
    (void)event;
    (void)user;
    push(CLOSE, NULL);
    return TRUE;
}

static void open_dialog(gboolean folder) {
    GtkFileChooserNative *dialog = gtk_file_chooser_native_new(
        folder ? "Open Folder" : "Open", GTK_WINDOW(view.window),
        folder ? GTK_FILE_CHOOSER_ACTION_SELECT_FOLDER : GTK_FILE_CHOOSER_ACTION_OPEN,
        "_Open", "_Cancel");
    GtkFileChooser *chooser = GTK_FILE_CHOOSER(dialog);
    gtk_file_chooser_set_select_multiple(chooser, !folder);
    if (gtk_native_dialog_run(GTK_NATIVE_DIALOG(dialog)) == GTK_RESPONSE_ACCEPT) {
        GSList *names = gtk_file_chooser_get_filenames(chooser);
        for (GSList *p = names; p; p = p->next) push(OPEN, p->data);
        g_slist_free_full(names, g_free);
    }
    g_object_unref(dialog);
}

const char *rk_gui_destination(const char *suggested) {
    GtkFileChooserNative *dialog = gtk_file_chooser_native_new(
        "Save As", GTK_WINDOW(view.window), GTK_FILE_CHOOSER_ACTION_SAVE, "_Save", "_Cancel");
    GtkFileChooser *chooser = GTK_FILE_CHOOSER(dialog);
    gtk_file_chooser_set_current_name(chooser, suggested);
    gtk_file_chooser_set_do_overwrite_confirmation(chooser, TRUE);
    g_clear_pointer(&view.destination, g_free);
    if (gtk_native_dialog_run(GTK_NATIVE_DIALOG(dialog)) == GTK_RESPONSE_ACCEPT)
        view.destination = gtk_file_chooser_get_filename(chooser);
    g_object_unref(dialog);
    return view.destination;
}

int rk_gui_close_decision(void) {
    GtkWidget *dialog = gtk_message_dialog_new(GTK_WINDOW(view.window),
        GTK_DIALOG_MODAL | GTK_DIALOG_DESTROY_WITH_PARENT, GTK_MESSAGE_WARNING, GTK_BUTTONS_NONE,
        "You have unsaved changes");
    gtk_dialog_add_buttons(GTK_DIALOG(dialog), "_Keep Editing", 0, "_Save All", 1,
                           "_Discard Changes", 2, NULL);
    gtk_dialog_set_default_response(GTK_DIALOG(dialog), 0);
    int result = gtk_dialog_run(GTK_DIALOG(dialog));
    gtk_widget_destroy(dialog);
    return result;
}

static GtkClipboard *clipboard_for(int primary) {
    return gtk_clipboard_get(primary ? GDK_SELECTION_PRIMARY : GDK_SELECTION_CLIPBOARD);
}

// GTK asks for the text later. Keep a native copy while we own the
// selection, and acknowledge a cut only after GTK accepts ownership.
static void provide_text(GtkClipboard *clip, GtkSelectionData *data, guint info, gpointer user) {
    (void)clip; (void)info;
    gtk_selection_data_set_text(data, user, -1);
}

static void release_text(GtkClipboard *clip, gpointer user) {
    (void)clip;
    g_free(user);
}

int rk_gui_copy(const void *text, size_t n, int primary) {
    if (n > G_MAXINT || (n && memchr(text, 0, n))) return 0;
    GtkClipboard *clipboard = clipboard_for(primary);
    GtkTargetEntry formats[] = {
        {"UTF8_STRING", 0, 0}, {"TEXT", 0, 0}, {"STRING", 0, 0},
        {"COMPOUND_TEXT", 0, 0}, {"text/plain;charset=utf-8", 0, 0}, {"text/plain", 0, 0}
    };
    char *copy = n ? g_strndup(text, n) : g_strdup("");
    if (!gtk_clipboard_set_with_data(clipboard, formats, G_N_ELEMENTS(formats),
                                     provide_text, release_text, copy)) {
        g_free(copy);
        return 0;
    }
    if (!primary) gtk_clipboard_set_can_store(clipboard, NULL, 0);
    return 1;
}

static void paste(GtkClipboard *clipboard, const char *text, gpointer user) {
    (void)clipboard;
    enqueue((RKInput){.type = PASTE, .x = (int64_t)(intptr_t)user, .y = text != NULL,
                      .text = text, .length = text ? (int64_t)strlen(text) : 0});
}

void rk_gui_paste(int64_t request, int primary) {
    gtk_clipboard_request_text(clipboard_for(primary), paste, (gpointer)(intptr_t)request);
}

static void clicked(GtkMenuItem *item, gpointer user) {
    (void)item;
    const char *cmd = user;
    if (!strcmp(cmd, "open")) open_dialog(FALSE);
    else if (!strcmp(cmd, "folder")) open_dialog(TRUE);
    else if (!strcmp(cmd, "larger")) resize_font(view.point + 1);
    else if (!strcmp(cmd, "smaller")) resize_font(view.point - 1);
    else push(MENU, cmd);
}

typedef struct { const char *title, *command; guint key; int shift; } Action;

static void menu(GtkWidget *bar, const char *title, const Action *actions) {
    GtkWidget *root = gtk_menu_item_new_with_mnemonic(title);
    GtkWidget *list = gtk_menu_new();
    gtk_menu_item_set_submenu(GTK_MENU_ITEM(root), list);
    gtk_menu_shell_append(GTK_MENU_SHELL(bar), root);
    for (const Action *a = actions; a->title; a++) {
        GtkWidget *item = gtk_menu_item_new_with_mnemonic(a->title);
        g_signal_connect(item, "activate", G_CALLBACK(clicked), (gpointer)a->command);
        if (a->key) gtk_widget_add_accelerator(item, "activate", view.shortcuts, a->key,
            GDK_CONTROL_MASK | (a->shift ? GDK_SHIFT_MASK : 0), GTK_ACCEL_VISIBLE);
        gtk_menu_shell_append(GTK_MENU_SHELL(list), item);
    }
}

static GtkWidget *menubar(void) {
    static const Action file[] = {
        {"_New Buffer", "enew", GDK_KEY_n, 1},
        {"_Open…", "open", GDK_KEY_o, 1},
        {"Open _Folder…", "folder", 0, 0},
        {"Find Files…", "files", GDK_KEY_o, 0},
        {"_Save", "save", GDK_KEY_s, 0},
        {"Save _As…", "saveas", GDK_KEY_s, 1},
        {"Save A_ll", "wa", 0, 0},
        {"_Close Window", "close", GDK_KEY_w, 1},
        {"_Quit", "quit", GDK_KEY_q, 1},
        {0}
    };
    // Plain Control-C/X/V belong to the editor's modal keymaps.
    static const Action edit[] = {
        {"_Undo", "undo", GDK_KEY_z, 0}, {"_Redo", "redo", GDK_KEY_z, 1},
        {"Cu_t", "cut", GDK_KEY_x, 1}, {"_Copy", "copy", GDK_KEY_c, 1},
        {"_Paste", "paste", GDK_KEY_v, 1}, {"Select _All", "select", GDK_KEY_a, 1},
        {"_Find…", "search", GDK_KEY_f, 1},
        {0}
    };
    static const Action tools[] = {
        {"Project _Tree", "tree", GDK_KEY_e, 1},
        {"_Commands…", "commands", GDK_KEY_p, 1},
        {"_Larger Text", "larger", GDK_KEY_equal, 0},
        {"_Smaller Text", "smaller", GDK_KEY_minus, 0},
        {"_Keys", "help", 0, 0}, {"_About Red K1", "version", 0, 0},
        {0}
    };
    GtkWidget *bar = gtk_menu_bar_new();
    menu(bar, "_File", file);
    menu(bar, "_Edit", edit);
    menu(bar, "_View", tools);
    return bar;
}

static void dropped(GtkWidget *widget, GdkDragContext *ctx, gint x, gint y,
                    GtkSelectionData *data, guint info, guint time, gpointer user) {
    (void)widget;
    (void)x;
    (void)y;
    (void)info;
    (void)user;
    gchar **uris = gtk_selection_data_get_uris(data);
    gboolean accepted = FALSE;
    for (int i = 0; uris && uris[i] && i < 256; i++) {
        char *host = NULL;
        char *file = g_filename_from_uri(uris[i], &host, NULL);
        if (file && (!host || !strcmp(host, "localhost"))) {
            push(OPEN, file);
            accepted = TRUE;
        }
        g_free(host);
        g_free(file);
    }
    g_strfreev(uris);
    gtk_drag_finish(ctx, accepted, FALSE, time);
}

int rk_gui_start(int hidden, int font) {
    g_set_prgname("red-k1-desktop");
    g_set_application_name("Red K1");
    if (!gtk_init_check(NULL, NULL)) return 0;
    view.window = hidden ? gtk_offscreen_window_new() : gtk_window_new(GTK_WINDOW_TOPLEVEL);
    gtk_window_set_title(GTK_WINDOW(view.window), "Red K1");
    gtk_window_set_default_size(GTK_WINDOW(view.window), 1080, 680);
    gtk_window_set_icon_name(GTK_WINDOW(view.window), "red-k1");
    view.shortcuts = gtk_accel_group_new();
    gtk_window_add_accel_group(GTK_WINDOW(view.window), view.shortcuts);
    GtkWidget *box = gtk_box_new(GTK_ORIENTATION_VERTICAL, 0);
    gtk_container_add(GTK_CONTAINER(view.window), box);
    gtk_box_pack_start(GTK_BOX(box), menubar(), FALSE, FALSE, 0);
    view.canvas = gtk_drawing_area_new();
    gtk_widget_set_size_request(view.canvas, 340, 190);
    gtk_widget_set_can_focus(view.canvas, TRUE);
    gtk_box_pack_start(GTK_BOX(box), view.canvas, TRUE, TRUE, 0);
    gtk_widget_add_events(view.canvas, GDK_BUTTON_PRESS_MASK | GDK_BUTTON_RELEASE_MASK |
        GDK_BUTTON1_MOTION_MASK | GDK_SCROLL_MASK | GDK_SMOOTH_SCROLL_MASK | GDK_FOCUS_CHANGE_MASK);
    view.ime = gtk_im_multicontext_new();
    g_signal_connect(view.ime, "preedit-start", G_CALLBACK(composition), GINT_TO_POINTER(1));
    g_signal_connect(view.ime, "preedit-end", G_CALLBACK(composition), NULL);
    g_signal_connect(view.ime, "commit", G_CALLBACK(commit), NULL);
    g_signal_connect(view.ime, "preedit-changed", G_CALLBACK(preedit), NULL);
    g_signal_connect(view.window, "delete-event", G_CALLBACK(request_close), NULL);
    g_signal_connect(view.window, "key-press-event", G_CALLBACK(keyboard), NULL);
    g_signal_connect(view.window, "key-release-event", G_CALLBACK(keyboard), NULL);
    g_signal_connect(view.canvas, "draw", G_CALLBACK(paint), NULL);
    g_signal_connect(view.canvas, "size-allocate", G_CALLBACK(resized), NULL);
    g_signal_connect(view.canvas, "focus-in-event", G_CALLBACK(focus), NULL);
    g_signal_connect(view.canvas, "focus-out-event", G_CALLBACK(focus), NULL);
    g_signal_connect(view.canvas, "event", G_CALLBACK(pointer), NULL);
    gtk_drag_dest_set(view.canvas, GTK_DEST_DEFAULT_ALL, NULL, 0, GDK_ACTION_COPY);
    gtk_drag_dest_add_uri_targets(view.canvas);
    g_signal_connect(view.canvas, "drag-data-received", G_CALLBACK(dropped), NULL);
    atk_object_set_name(gtk_widget_get_accessible(view.canvas), "Editor");
    view.layout = gtk_widget_create_pango_layout(view.canvas, NULL);
    view.font = pango_font_description_from_string("Monospace");
    PangoAttrList *attributes = pango_attr_list_new();
    pango_attr_list_insert(attributes, pango_attr_font_features_new("liga=0,clig=0,calt=0"));
    pango_layout_set_attributes(view.layout, attributes);
    pango_attr_list_unref(attributes);
    resize_font(font);
    gtk_widget_show_all(view.window);
    gtk_widget_grab_focus(view.canvas);
    gtk_im_context_set_client_window(view.ime, gtk_widget_get_window(view.canvas));
    return 1;
}

static gboolean wake(gpointer data) {
    (void)data;
    return G_SOURCE_REMOVE;
}

int rk_gui_event(RKInput *input, int timeout) {
    free_input(view.last);
    view.last = NULL;
    if (g_queue_is_empty(&view.pending)) {
        GSource *timer = timeout > 0 ? g_timeout_source_new((guint)timeout) : NULL;
        if (timer) {
            g_source_set_callback(timer, wake, NULL, NULL);
            g_source_attach(timer, NULL);
        }
        g_main_context_iteration(NULL, timeout > 0);
        if (timer) {
            g_source_destroy(timer);
            g_source_unref(timer);
        }
    }
    view.last = g_queue_pop_head(&view.pending);
    if (!view.last) return 0;
    *input = *view.last;
    return 1;
}

int rk_gui_test_commit(const char *text) {
    guint count = view.pending.length;
    g_signal_emit_by_name(view.ime, "preedit-start");
    if (text) g_signal_emit_by_name(view.ime, "commit", text);
    g_signal_emit_by_name(view.ime, "preedit-end");
    return !view.composing && view.pending.length == count + (text ? 1U : 0U);
}

void rk_gui_test_alt_click(int column, int row) {
    GdkEvent event = {0};
    event.button.button = 1;
    event.button.x = INSET + (column + 0.5) * view.pitch;
    event.button.y = INSET + (row + 0.5) * view.line;
    event.button.state = GDK_MOD1_MASK;
    event.type = GDK_BUTTON_PRESS;
    pointer(view.canvas, &event, NULL);
    event.type = GDK_BUTTON_RELEASE;
    pointer(view.canvas, &event, NULL);
}

void rk_gui_test_key(const char *text) {
    GdkEventKey event = {0};
    event.type = GDK_KEY_PRESS;
    event.window = gtk_widget_get_window(view.canvas);
    event.keyval = gdk_unicode_to_keyval(g_utf8_get_char(text));
    event.string = (char *)text;
    event.length = (int)strlen(text);
    keyboard(view.window, &event, NULL);
}

int rk_gui_capture(const char *destination) {
    if (!view.surface) return 0;
    cairo_surface_t *snapshot = cairo_image_surface_create(CAIRO_FORMAT_RGB24, view.width, view.height);
    cairo_t *cr = cairo_create(snapshot);
    paint(view.canvas, cr, NULL);
    cairo_destroy(cr);
    cairo_status_t status = cairo_surface_write_to_png(snapshot, destination);
    cairo_surface_destroy(snapshot);
    return status == CAIRO_STATUS_SUCCESS;
}

void rk_gui_end(void) {
    gtk_im_context_set_client_window(view.ime, NULL);
    gtk_widget_destroy(view.window);
    free_surface();
    g_object_unref(view.ime);
    g_object_unref(view.shortcuts);
    g_object_unref(view.layout);
    pango_font_description_free(view.font);
    g_free(view.destination);
    g_free(view.marked);
    free_input(view.last);
    while (!g_queue_is_empty(&view.pending)) free_input(g_queue_pop_head(&view.pending));
    memset(&view, 0, sizeof(view));
}
