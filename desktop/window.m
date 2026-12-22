// AppKit owns presentation and input methods. There is no document in this
// process layer. K1 supplies positioned runs and consumes ordered events.
#import <Cocoa/Cocoa.h>
#import <math.h>
#import "window.h"

@interface RKEvent : NSObject
@property RKInput input;
@property(copy) NSData *bytes;
@end
@implementation RKEvent
@end

@interface RKRun : NSObject
@property NSInteger x, width;
@property(strong) NSColor *background, *foreground;
@property int separator;
@property(copy) NSAttributedString *string;
@end
@implementation RKRun
@end

static NSMutableArray<RKEvent *> *events;
static RKEvent *delivered;
static NSWindow *window;
static BOOL smoke;
static const CGFloat inset = 6;

static void queue(RKInput input, NSString *text) {
    RKEvent *event = [RKEvent new];
    event.input = input;
    event.bytes = [text dataUsingEncoding:NSUTF8StringEncoding];
    [events addObject:event];
}

static void push(int type, NSString *text) { queue((RKInput){.type = type}, text); }
static NSString *string(const void *bytes, size_t length) {
    return [[NSString alloc] initWithBytes:bytes length:length encoding:NSUTF8StringEncoding] ?: @"";
}

static NSColor *color(uint32_t rgb) {
    return [NSColor colorWithSRGBRed:((rgb >> 16) & 255) / 255.
                               green:((rgb >> 8) & 255) / 255.
                                blue:(rgb & 255) / 255. alpha:1];
}

// AppKit indexes strings in UTF-16. K1 supplies the stops for the same
// graphemes it painted, including wide cells and combined emoji.
@interface RKTextRow : NSObject
@property(copy) NSString *text;
@property(copy) NSData *offsets;
@property NSUInteger start;
@end

@implementation RKTextRow
- (NSUInteger)offset:(NSUInteger)column {
    const uint32_t *units = self.offsets.bytes;
    NSUInteger count = self.offsets.length / sizeof(*units);
    return column < count ? units[column] : self.text.length;
}
- (NSUInteger)column:(NSUInteger)offset {
    NSUInteger x = 0;
    while ([self offset:x] < offset && [self offset:x] < self.text.length) ++x;
    return x;
}
@end

@interface Canvas : NSView <NSTextInputClient>
@property(strong) NSMutableArray<NSMutableArray<RKRun *> *> *rows;
@property(strong) NSMutableArray<RKTextRow *> *reading;
@property NSRange readingSelection;
@property BOOL textChanged;
@property(strong) NSFont *regular, *bold, *icons;
@property(strong) NSColor *paper, *accent;
@property(copy) NSAttributedString *marked;
@property NSRange markSelection;
@property CGFloat pitch, line, fontSize;
@property NSInteger cx, cy;
@property BOOL cursorVisible, cursorBar, interpretingMarkedText;
- (void)resizeFont:(CGFloat)size;
@end

static Canvas *canvas;

// AppKit does not search its usual fallback fonts for private-use text.
// Prefer a single-cell face and verify both icon planes before advertising it.
static NSFont *iconFont(CGFloat size) {
    NSFontManager *manager = NSFontManager.sharedFontManager;
    NSArray *preferred = @[@"JetBrainsMono Nerd Font Mono", @"Symbols Nerd Font Mono", @"JetBrainsMono Nerd Font"];
    for (NSString *name in [preferred arrayByAddingObjectsFromArray:manager.availableFontFamilies]) {
        if (![name localizedCaseInsensitiveContainsString:@"Nerd Font"]) continue;
        NSFont *font = [manager fontWithFamily:name traits:0 weight:5 size:size];
        NSCharacterSet *coverage = font.coveredCharacterSet;
        if ([coverage characterIsMember:0xe68b] && [coverage longCharacterIsMember:0xf0214]) return font;
    }
    return nil;
}

@implementation Canvas
- (BOOL)isFlipped { return YES; }
- (BOOL)isOpaque { return YES; }
- (BOOL)acceptsFirstResponder { return YES; }
- (void)resizeFont:(CGFloat)size {
    _fontSize = fmax(9, fmin(44, size));
    _regular = [NSFont monospacedSystemFontOfSize:_fontSize weight:NSFontWeightRegular];
    _bold = [NSFont monospacedSystemFontOfSize:_fontSize weight:NSFontWeightSemibold];
    _icons = iconFont(_fontSize);
    _pitch = [@"M" sizeWithAttributes:@{NSFontAttributeName: _regular}].width;
    _line = ceil(_regular.ascender - _regular.descender + _regular.leading) + 3;
    push(8, nil);
}
- (NSRect)cell:(NSInteger)x row:(NSInteger)y count:(NSInteger)n {
    return NSMakeRect(inset + x * _pitch, inset + y * _line, n * _pitch, _line);
}
- (NSRect)caret { return [self cell:_cx row:_cy count:1]; }
- (void)drawRect:(NSRect)rect {
    [_paper setFill];
    NSRectFill(rect);
    for (NSUInteger y = 0; y < _rows.count; ++y) {
        if (inset + (y + 1) * _line < NSMinY(rect) || inset + y * _line > NSMaxY(rect)) continue;
        for (RKRun *run in _rows[y]) {
            NSRect area = [self cell:run.x row:y count:run.width];
            [run.background setFill];
            NSRectFill(area);
            [NSGraphicsContext saveGraphicsState];
            NSRectClip(area);
            if (run.separator) {
                CGFloat x = run.separator < 3 ? NSMinX(area) : NSMaxX(area);
                CGFloat tip = run.separator < 3 ? NSMaxX(area) : NSMinX(area);
                NSBezierPath *arrow = [NSBezierPath bezierPath];
                [arrow moveToPoint:NSMakePoint(x, NSMinY(area))];
                [arrow lineToPoint:NSMakePoint(tip, NSMidY(area))];
                [arrow lineToPoint:NSMakePoint(x, NSMaxY(area))];
                [run.foreground set];
                if (run.separator & 1) [arrow fill];
                else { arrow.lineWidth = 1.5; [arrow stroke]; }
            } else {
                [run.string drawAtPoint:NSMakePoint(area.origin.x, area.origin.y + 1)];
            }
            [NSGraphicsContext restoreGraphicsState];
        }
    }
    NSRect caret = [self caret];
    if (_cursorVisible) {
        if (_cursorBar) caret.size.width = 2;
        [[_accent colorWithAlphaComponent:_cursorBar ? 1 : .48] setFill];
        NSRectFillUsingOperation(caret, NSCompositingOperationSourceOver);
        if (!_cursorBar) { [_accent setStroke]; [NSBezierPath strokeRect:NSInsetRect(caret, .5, .5)]; }
    }
    if (_marked.length) {
        [_paper setFill];
        NSRectFill(NSMakeRect(caret.origin.x, caret.origin.y, _marked.size.width, _line));
        [_marked drawAtPoint:caret.origin];
    }
}

- (NSInteger)accessibilityNumberOfCharacters {
    RKTextRow *last = _reading.lastObject;
    return last.start + last.text.length;
}
- (id)accessibilityValue {
    NSMutableString *value = [NSMutableString stringWithCapacity:self.accessibilityNumberOfCharacters];
    for (RKTextRow *row in _reading) {
        if (row.start) [value appendString:@"\n"];
        [value appendString:row.text ?: @""];
    }
    return value;
}
- (NSRange)accessibilityVisibleCharacterRange {
    return NSMakeRange(0, self.accessibilityNumberOfCharacters);
}
- (NSRange)accessibilitySelectedTextRange { return _readingSelection; }
- (NSArray *)accessibilitySelectedTextRanges {
    return _readingSelection.location == NSNotFound ? @[] : @[[NSValue valueWithRange:_readingSelection]];
}
- (NSString *)accessibilityStringForRange:(NSRange)range {
    NSUInteger length = self.accessibilityNumberOfCharacters;
    if (range.location > length || range.length > length - range.location) return nil;
    return [self.accessibilityValue substringWithRange:range];
}
- (NSString *)accessibilitySelectedText {
    return [self accessibilityStringForRange:_readingSelection];
}
- (NSInteger)accessibilityLineForIndex:(NSInteger)index {
    if (index < 0 || index > self.accessibilityNumberOfCharacters) return NSNotFound;
    for (NSUInteger i = _reading.count; i > 0; --i) {
        if (_reading[i - 1].start <= (NSUInteger)index) return i - 1;
    }
    return NSNotFound;
}
- (NSRange)accessibilityRangeForLine:(NSInteger)line {
    if (line < 0 || (NSUInteger)line >= _reading.count) return NSMakeRange(NSNotFound, 0);
    RKTextRow *row = _reading[line];
    return NSMakeRange(row.start, row.text.length + ((NSUInteger)line + 1 < _reading.count));
}
- (NSRange)accessibilityRangeForIndex:(NSInteger)index {
    NSInteger line = [self accessibilityLineForIndex:index];
    if (line == NSNotFound) return NSMakeRange(NSNotFound, 0);
    RKTextRow *row = _reading[line];
    NSUInteger position = index - row.start;
    if (position == row.text.length) return NSMakeRange(index, (NSUInteger)line + 1 < _reading.count);
    NSRange local = [row.text rangeOfComposedCharacterSequenceAtIndex:position];
    return NSMakeRange(row.start + local.location, local.length);
}
- (NSRange)accessibilityRangeForPosition:(NSPoint)point {
    NSPoint p = [self convertPoint:[self.window convertPointFromScreen:point] fromView:nil];
    if (!NSPointInRect(p, self.bounds) || p.x < inset || p.y < inset) return NSMakeRange(NSNotFound, 0);
    NSUInteger y = floor((p.y - inset) / _line);
    if (y >= _reading.count) return NSMakeRange(NSNotFound, 0);
    RKTextRow *row = _reading[y];
    return [self accessibilityRangeForIndex:row.start + [row offset:floor((p.x - inset) / _pitch)]];
}
- (NSRect)accessibilityFrameForRange:(NSRange)range {
    NSUInteger length = self.accessibilityNumberOfCharacters;
    if (range.location > length || range.length > length - range.location) return NSZeroRect;
    NSInteger first = [self accessibilityLineForIndex:range.location];
    NSInteger last = [self accessibilityLineForIndex:NSMaxRange(range)];
    if (first == NSNotFound || last == NSNotFound) return NSZeroRect;
    RKTextRow *row = _reading[first];
    NSInteger x = [row column:range.location - row.start];
    NSInteger end = [row column:NSMaxRange(range) - row.start];
    NSRect rect = [self cell:x row:first count:MAX(1, end - x)];
    if (last > first) {
        rect = NSMakeRect(inset, rect.origin.y, NSWidth(self.bounds) - 2 * inset, _line * (last - first + 1));
    }
    return [self.window convertRectToScreen:[self convertRect:rect toView:nil]];
}

- (void)keyDown:(NSEvent *)event {
    if (_marked.length) {
        // Some input methods unmark the text immediately before insertText.
        _interpretingMarkedText = YES;
        [self interpretKeyEvents:@[event]];
        _interpretingMarkedText = NO;
        return;
    }
    NSString *special = nil;
    switch (event.keyCode) {
        case 53: special = @"Esc"; break;
        case 36: case 76: special = @"Enter"; break;
        case 48: special = @"Tab"; break;
        case 51: special = @"BS"; break;
        case 117: special = @"Delete"; break;
        case 123: special = @"Left"; break;
        case 124: special = @"Right"; break;
        case 125: special = @"Down"; break;
        case 126: special = @"Up"; break;
        case 115: special = @"Home"; break;
        case 119: special = @"End"; break;
        case 116: special = @"PageUp"; break;
        case 121: special = @"PageDown"; break;
        case 122: special = @"F1"; break;
    }
    NSEventModifierFlags flags = event.modifierFlags;
    BOOL ctrl = flags & NSEventModifierFlagControl;
    if (special || ctrl) {
        NSString *name = special ?: event.charactersIgnoringModifiers.lowercaseString;
        if ([name isEqualToString:@" "]) name = @"Space";
        NSString *code = [NSString stringWithFormat:@"<%@%@%@%@>", ctrl ? @"C-" : @"",
            flags & NSEventModifierFlagOption ? @"A-" : @"",
            (flags & NSEventModifierFlagShift) && special ? @"S-" : @"", name];
        if (![event isARepeat] || !([code isEqualToString:@"<C-s>"] || [code isEqualToString:@"<Enter>"]))
            push(1, code);
        return;
    }
    if (!(flags & NSEventModifierFlagCommand)) [self interpretKeyEvents:@[event]];
}

- (void)insertText:(id)text replacementRange:(NSRange)range {
    (void)range;
    NSString *value = [text isKindOfClass:[NSAttributedString class]] ? [text string] : text;
    BOOL composition = self.hasMarkedText || _interpretingMarkedText;
    [self unmarkText];
    if (value.length) push(composition ? RK_IME_COMMIT : 2, value);
}
- (void)setMarkedText:(id)text selectedRange:(NSRange)selection replacementRange:(NSRange)replacement {
    (void)replacement;
    NSString *value = [text isKindOfClass:[NSAttributedString class]] ? [text string] : text;
    self.marked = [[NSAttributedString alloc] initWithString:value attributes:@{
        NSFontAttributeName: _regular, NSForegroundColorAttributeName: _accent,
        NSUnderlineStyleAttributeName: @(NSUnderlineStyleSingle)
    }];
    _markSelection = selection;
    self.needsDisplay = YES;
}
- (void)unmarkText { self.marked = nil; self.needsDisplay = YES; }
- (BOOL)hasMarkedText { return _marked.length > 0; }
- (NSRange)markedRange { return _marked.length ? NSMakeRange(0, _marked.length) : NSMakeRange(NSNotFound, 0); }
- (NSRange)selectedRange { return _marked.length ? _markSelection : NSMakeRange(0, 0); }
- (NSArray<NSAttributedStringKey> *)validAttributesForMarkedText { return @[]; }
- (NSAttributedString *)attributedSubstringForProposedRange:(NSRange)r actualRange:(NSRangePointer)actual {
    if (r.location > _marked.length || r.length > _marked.length - r.location) return nil;
    if (actual) *actual = r;
    return [_marked attributedSubstringFromRange:r];
}
- (NSRect)firstRectForCharacterRange:(NSRange)range actualRange:(NSRangePointer)actual {
    if (actual) *actual = range;
    return [window convertRectToScreen:[self convertRect:[self caret] toView:nil]];
}
- (NSUInteger)characterIndexForPoint:(NSPoint)p { (void)p; return NSNotFound; }
- (void)doCommandBySelector:(SEL)command {
    if (command == @selector(cancelOperation:)) [self unmarkText];
}

- (void)point:(NSEvent *)e button:(int)b release:(BOOL)release {
    NSPoint p = [self convertPoint:e.locationInWindow fromView:nil];
    int64_t x = fmax(0, floor((p.x - inset) / _pitch));
    int64_t y = fmax(0, floor((p.y - inset) / _line));
    NSEventModifierFlags flags = e.modifierFlags;
    b |= rk_mouse_modifiers(flags & NSEventModifierFlagShift, flags & NSEventModifierFlagOption,
                            flags & NSEventModifierFlagControl);
    queue((RKInput){.type=4, .x=x, .y=y, .button=b, .release=release}, nil);
}
- (void)mouseDown:(NSEvent *)e { [self point:e button:0 release:NO]; }
- (void)mouseDragged:(NSEvent *)e { [self point:e button:32 release:NO]; }
- (void)mouseUp:(NSEvent *)e { [self point:e button:0 release:YES]; }
- (void)scrollWheel:(NSEvent *)e {
    if (e.scrollingDeltaY) [self point:e button:e.scrollingDeltaY > 0 ? 64 : 65 release:NO];
}
@end

@interface Controller : NSObject <NSWindowDelegate, NSApplicationDelegate>
@end
static Controller *controller;

@implementation Controller
- (BOOL)windowShouldClose:(NSWindow *)sender { (void)sender; push(7, nil); return NO; }
- (NSApplicationTerminateReply)applicationShouldTerminate:(NSApplication *)sender {
    (void)sender; push(7, nil); return NSTerminateCancel;
}
- (void)application:(NSApplication *)sender openFiles:(NSArray<NSString *> *)names {
    for (NSString *name in names) push(6, name);
    [sender replyToOpenOrPrint:NSApplicationDelegateReplySuccess];
}
- (void)windowDidResize:(NSNotification *)n { (void)n; push(8, nil); }
- (void)action:(NSMenuItem *)item {
    NSString *command = item.representedObject;
    if ([command isEqualToString:@"open"]) {
        NSOpenPanel *panel = [NSOpenPanel openPanel];
        panel.canChooseDirectories = YES;
        panel.allowsMultipleSelection = YES;
        if ([panel runModal] == NSModalResponseOK) {
            for (NSURL *url in panel.URLs) push(6, url.path);
        }
    } else if ([command isEqualToString:@"larger"] || [command isEqualToString:@"smaller"]) {
        [canvas resizeFont:canvas.fontSize + ([command isEqualToString:@"larger"] ? 1 : -1)];
    } else push(5, command);
}
@end

static void menu(NSMenu *root, NSString *title, NSArray<NSArray *> *items) {
    NSMenuItem *parent = [root addItemWithTitle:title action:nil keyEquivalent:@""];
    NSMenu *submenu = [NSMenu new];
    parent.submenu = submenu;
    for (NSArray *spec in items) {
        NSMenuItem *item = [submenu addItemWithTitle:spec[0] action:@selector(action:) keyEquivalent:spec[1]];
        item.target = controller;
        item.representedObject = spec[2];
    }
}

int rk_gui_start(int hidden, int font) {
    @autoreleasepool {
        smoke = hidden;
        events = [NSMutableArray array];
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:smoke ? NSApplicationActivationPolicyAccessory : NSApplicationActivationPolicyRegular];
        controller = [Controller new];
        NSApp.delegate = controller;
        NSMenu *root = [NSMenu new];
        menu(root, @"Red K1", @[@[@"About Red K1", @"", @"version"], @[@"Quit Red K1", @"q", @"quit"]]);
        menu(root, @"File", @[@[@"New Buffer",@"n",@"enew"], @[@"Open…",@"o",@"open"],
             @[@"Find File…",@"p",@"files"], @[@"Save",@"s",@"save"], @[@"Save As…",@"S",@"saveas"],
             @[@"Save All",@"",@"wa"], @[@"Close Window",@"w",@"close"]]);
        menu(root, @"Edit", @[@[@"Undo",@"z",@"undo"], @[@"Redo",@"Z",@"redo"], @[@"Cut",@"x",@"cut"],
             @[@"Copy",@"c",@"copy"], @[@"Paste",@"v",@"paste"], @[@"Select All",@"a",@"select"], @[@"Find…",@"f",@"search"]]);
        menu(root, @"View", @[@[@"Project Tree",@"e",@"tree"], @[@"Commands…",@"P",@"commands"],
             @[@"Larger Text",@"=",@"larger"], @[@"Smaller Text",@"-",@"smaller"], @[@"Keys",@"",@"help"]]);
        NSApp.mainMenu = root;
        NSRect area = NSMakeRect(0, 0, 1080, 680);
        window = [[NSWindow alloc] initWithContentRect:area styleMask:
            NSWindowStyleMaskTitled | NSWindowStyleMaskResizable | NSWindowStyleMaskMiniaturizable |
            NSWindowStyleMaskClosable backing:NSBackingStoreBuffered defer:NO];
        window.title = @"Red K1";
        window.minSize = NSMakeSize(340, 190);
        window.delegate = controller;
        window.releasedWhenClosed = NO;
        canvas = [[Canvas alloc] initWithFrame:area];
        canvas.rows = [NSMutableArray array];
        canvas.reading = [NSMutableArray array];
        canvas.readingSelection = NSMakeRange(NSNotFound, 0);
        canvas.accessibilityElement = YES;
        canvas.accessibilityRole = NSAccessibilityTextAreaRole;
        canvas.paper = color(0x101014);
        canvas.accent = color(0xE5484D);
        [canvas resizeFont:font];
        window.contentView = canvas;
        [window makeFirstResponder:canvas];
        [window center];
        [NSApp finishLaunching];
        if (!smoke) {
            [window makeKeyAndOrderFront:nil];
            [NSApp activate];
        }
    }
    return 1;
}

int rk_gui_event(RKInput *input, int timeout) {
    @autoreleasepool {
        if (!events.count) {
            NSEvent *e = [NSApp nextEventMatchingMask:NSEventMaskAny
                 untilDate:[NSDate dateWithTimeIntervalSinceNow:timeout / 1000.]
                 inMode:NSDefaultRunLoopMode dequeue:YES];
            if (e) [NSApp sendEvent:e];
            [NSApp updateWindows];
        }
        if (!events.count) return 0;
        // Keep the borrowed bytes alive until K1 asks for the next event.
        delivered = events.firstObject;
        [events removeObjectAtIndex:0];
        *input = delivered.input;
        input->text = delivered.bytes.bytes;
        input->length = delivered.bytes.length;
        return 1;
    }
}

int rk_gui_icons(void) {
    return canvas.icons != nil;
}

void rk_gui_size(int64_t *cols, int64_t *rows) {
    *cols = fmax(1, floor((canvas.bounds.size.width - 2 * inset) / canvas.pitch));
    *rows = fmax(1, floor((canvas.bounds.size.height - 2 * inset) / canvas.line));
}

void rk_gui_frame(int64_t rows, uint32_t background, uint32_t accent, int light, const char *title) {
    @autoreleasepool {
        canvas.paper = color(background);
        canvas.accent = color(accent);
        window.appearance = [NSAppearance appearanceNamed:light ? NSAppearanceNameAqua : NSAppearanceNameDarkAqua];
        window.title = [NSString stringWithUTF8String:title] ?: @"Red K1";
        while ((NSInteger)canvas.rows.count < rows) [canvas.rows addObject:[NSMutableArray array]];
        while ((NSInteger)canvas.rows.count > rows) [canvas.rows removeLastObject];
        if ((NSInteger)canvas.reading.count != rows) canvas.textChanged = YES;
        while ((NSInteger)canvas.reading.count < rows) [canvas.reading addObject:[RKTextRow new]];
        while ((NSInteger)canvas.reading.count > rows) [canvas.reading removeLastObject];
    }
}

void rk_gui_run(int64_t x, int64_t y, int64_t width, uint32_t fg, uint32_t bg,
                int face, const void *data, size_t n) {
    @autoreleasepool {
        if (x == 0) [canvas.rows[y] removeAllObjects];
        RKRun *run = [RKRun new];
        run.x = x; run.width = width;
        run.background = color(bg);
        run.foreground = color(fg);
        run.separator = rk_powerline(data, n);
        if (!run.separator) {
            NSString *text = string(data, n);
            NSFont *font = (face & RK_BOLD) ? canvas.bold : canvas.regular;
            // The bridge sends each non-ASCII grapheme at its own grid offset.
            // High surrogates DB80–DBFF cover private-use planes 15 and 16.
            unichar first = text.length ? [text characterAtIndex:0] : 0;
            if (canvas.icons && ((first >= 0xe000 && first <= 0xf8ff) ||
                                 (first >= 0xdb80 && first <= 0xdbff))) font = canvas.icons;
            run.string = [[NSAttributedString alloc] initWithString:text attributes:@{
                NSForegroundColorAttributeName:color(fg), NSFontAttributeName:font,
                NSObliquenessAttributeName:(face & RK_ITALIC) ? @0.18 : @0,
                NSUnderlineStyleAttributeName:(face & RK_UNDERLINE) ? @(NSUnderlineStyleSingle) : @0,
                NSLigatureAttributeName:@0 }];
        }
        [canvas.rows[y] addObject:run];
        [canvas setNeedsDisplayInRect:[canvas cell:x row:y count:width]];
    }
}

void rk_gui_cursor(int64_t x, int64_t y, int bar, int visible) {
    @autoreleasepool {
        [canvas setNeedsDisplayInRect:canvas.caret];
        canvas.cx = x; canvas.cy = y; canvas.cursorBar = bar; canvas.cursorVisible = visible;
        [canvas setNeedsDisplayInRect:canvas.caret];
        [canvas.inputContext invalidateCharacterCoordinates];
        [window displayIfNeeded];
    }
}

void rk_gui_access_row(int64_t y, const void *data, size_t n, const uint32_t *offsets, size_t count) {
    @autoreleasepool {
        RKTextRow *row = canvas.reading[y];
        NSString *text = string(data, n);
        if (![row.text isEqualToString:text]) {
            row.text = text;
            canvas.textChanged = YES;
        }
        row.offsets = [NSData dataWithBytes:offsets length:count * sizeof(*offsets)];
    }
}

void rk_gui_access_focus(const char *label, int64_t x, int64_t y, int64_t end_x, int64_t end_y) {
    @autoreleasepool {
        if (canvas.textChanged) {
            NSUInteger start = 0;
            for (RKTextRow *row in canvas.reading) {
                row.start = start;
                start += row.text.length + 1;
            }
        }
        NSRange selected = NSMakeRange(NSNotFound, 0);
        if (y >= 0 && end_y >= y && (NSUInteger)end_y < canvas.reading.count) {
            RKTextRow *first = canvas.reading[y], *last = canvas.reading[end_y];
            NSUInteger from = first.start + [first offset:x];
            NSUInteger to = last.start + [last offset:end_x];
            if (to >= from) selected = NSMakeRange(from, to - from);
        }
        BOOL moved = !NSEqualRanges(selected, canvas.readingSelection);
        canvas.readingSelection = selected;
        NSString *focus = [NSString stringWithUTF8String:label];
        if (![canvas.accessibilityLabel isEqualToString:focus]) canvas.accessibilityLabel = focus;
        if (!smoke && canvas.textChanged) NSAccessibilityPostNotification(canvas, NSAccessibilityValueChangedNotification);
        if (!smoke && moved) NSAccessibilityPostNotification(canvas, NSAccessibilitySelectedTextChangedNotification);
        canvas.textChanged = NO;
    }
}

int rk_gui_test_access(void) {
    @autoreleasepool {
        if (!canvas.isAccessibilityElement || ![canvas.accessibilityRole isEqual:NSAccessibilityTextAreaRole]) return 0;
        if (NSAccessibilityUnignoredAncestor(canvas) != canvas) return 0;
        NSString *value = canvas.accessibilityValue;
        if (value.length != (NSUInteger)canvas.accessibilityNumberOfCharacters ||
            ![value containsString:@"é東京"]) return 0;
        NSRange selection = canvas.accessibilitySelectedTextRange;
        if ([canvas.accessibilityLabel isEqual:@"Command line"]) return selection.length == 0;
        if (![canvas.accessibilityLabel isEqual:@"sample.txt — Visual mode"]) return 0;
        if (![canvas.accessibilitySelectedText isEqual:@"é東"]) return 0;
        NSInteger line = [canvas accessibilityLineForIndex:selection.location];
        NSRange extent = [canvas accessibilityRangeForLine:line];
        if (![[canvas accessibilityStringForRange:extent] containsString:@"é東京"]) return 0;
        NSRect rect = [canvas accessibilityFrameForRange:selection];
        NSRange hit = [canvas accessibilityRangeForPosition:NSMakePoint(NSMaxX(rect) - 1, NSMidY(rect))];
        return !NSIsEmptyRect(rect) && [[canvas accessibilityStringForRange:hit] isEqual:@"東"] &&
            [canvas accessibilityStringForRange:NSMakeRange(NSNotFound, 4)] == nil;
    }
}

int rk_gui_copy(const void *data, size_t n, int primary) {
    if (primary) return 0;
    @autoreleasepool {
        NSPasteboard *pb = [NSPasteboard generalPasteboard];
        [pb clearContents];
        return [pb setString:string(data, n) forType:NSPasteboardTypeString];
    }
}
void rk_gui_paste(int64_t request, int primary) {
    @autoreleasepool {
        NSString *text = primary ? nil : [[NSPasteboard generalPasteboard] stringForType:NSPasteboardTypeString];
        queue((RKInput){.type=3, .x=request, .y=text != nil}, text);
    }
}

const char *rk_gui_destination(const char *suggested) {
    static NSString *name;
    @autoreleasepool {
        NSSavePanel *save = [NSSavePanel savePanel];
        save.nameFieldStringValue = [NSString stringWithUTF8String:suggested] ?: @"Untitled";
        if ([save runModal] != NSModalResponseOK) return NULL;
        name = save.URL.path;
        return name.UTF8String;
    }
}
int rk_gui_close_decision(void) {
    @autoreleasepool {
        NSAlert *alert = [NSAlert new];
        alert.messageText = @"You have unsaved changes";
        alert.informativeText = @"Keep editing, save all changed buffers, or discard the changes.";
        [alert addButtonWithTitle:@"Keep Editing"];
        [alert addButtonWithTitle:@"Save All"];
        [alert addButtonWithTitle:@"Discard Changes"];
        return (int)([alert runModal] - NSAlertFirstButtonReturn);
    }
}

int rk_gui_capture(const char *destination) {
    @autoreleasepool {
        NSBitmapImageRep *bitmap = [canvas bitmapImageRepForCachingDisplayInRect:canvas.bounds];
        [canvas cacheDisplayInRect:canvas.bounds toBitmapImageRep:bitmap];
        NSData *png = [bitmap representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
        return [png writeToFile:[NSString stringWithUTF8String:destination] options:NSDataWritingWithoutOverwriting error:nil];
    }
}
void rk_gui_test_alt_click(int column, int row) {
    @autoreleasepool {
        NSRect r = [canvas cell:column row:row count:1];
        NSPoint p = [canvas convertPoint:NSMakePoint(NSMidX(r), NSMidY(r)) toView:nil];
        for (int up = 0; up <= 1; up++) {
            NSEventType type = up ? NSEventTypeLeftMouseUp : NSEventTypeLeftMouseDown;
            NSEvent *e = [NSEvent mouseEventWithType:type location:p modifierFlags:NSEventModifierFlagOption
                timestamp:0 windowNumber:window.windowNumber context:nil eventNumber:0 clickCount:1 pressure:1];
            if (up) [canvas mouseUp:e];
            else [canvas mouseDown:e];
        }
    }
}

void rk_gui_test_key(const char *text) {
    @autoreleasepool {
        NSString *s = [NSString stringWithUTF8String:text];
        NSEvent *e = [NSEvent keyEventWithType:NSEventTypeKeyDown location:NSZeroPoint modifierFlags:0 timestamp:0
          windowNumber:window.windowNumber context:nil characters:s charactersIgnoringModifiers:s isARepeat:NO keyCode:0];
        [canvas keyDown:e];
    }
}
int rk_gui_test_commit(const char *text) {
    @autoreleasepool {
        NSUInteger pending = events.count;
        NSRange insertion = NSMakeRange(NSNotFound, 0);
        [canvas setMarkedText:@"to" selectedRange:NSMakeRange(2, 0) replacementRange:insertion];
        [canvas setMarkedText:@"tou" selectedRange:NSMakeRange(3, 0) replacementRange:insertion];
        NSRect target = [canvas firstRectForCharacterRange:canvas.selectedRange actualRange:NULL];
        if (!canvas.hasMarkedText || canvas.markedRange.length != 3 || events.count != pending ||
            NSIsEmptyRect(target)) return 0;
        if (!text) [canvas doCommandBySelector:@selector(cancelOperation:)];
        else [canvas insertText:[NSString stringWithUTF8String:text] replacementRange:insertion];
        return !canvas.hasMarkedText && events.count == pending + (text ? 1 : 0);
    }
}
void rk_gui_end(void) { [window orderOut:nil]; [window close]; }
