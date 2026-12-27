// The macOS host: one window, a Metal quad that shows the framebuffer, held keys, a gamepad and a
// sound ring buffer. No game logic lives here.
#import <AppKit/AppKit.h>
#import <AudioToolbox/AudioToolbox.h>
#import <GameController/GameController.h>
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#include <crt_externs.h>
#include <mach-o/dyld.h>
#include <stdatomic.h>
#include <stdint.h>

// Bit order must match the KEY_* constants in host.blood.
enum {
    KEY_LEFT = 1, KEY_RIGHT = 2, KEY_UP = 4, KEY_DOWN = 8, KEY_FIRE = 16, KEY_NOVA = 32,
    KEY_PAUSE = 64, KEY_START = 128, KEY_SHAKE = 256, KEY_FLASH = 512, KEY_HITSTOP = 1024,
    KEY_CRT = 2048, KEY_MUTE = 4096, KEY_SLOW = 8192, KEY_GORE = 16384, KEY_GLASS = 32768, KEY_PRECISE = 65536, KEY_LIGHT = 131072, KEY_MENU = 262144
};

@interface BrView : NSView
@end
@implementation BrView
- (BOOL)acceptsFirstResponder { return YES; }
- (BOOL)wantsUpdateLayer { return YES; }
- (CALayer *)makeBackingLayer { return [CAMetalLayer layer]; }
@end

@interface BrDelegate : NSObject <NSWindowDelegate>
@end

static NSWindow *g_window;
static BrView *g_view;
static BrDelegate *g_delegate;
static id<MTLDevice> g_device;
static id<MTLCommandQueue> g_queue;
static id<MTLRenderPipelineState> g_pipe;
static id<MTLTexture> g_tex[3];
static dispatch_semaphore_t g_frames;
static uint32_t g_tex_i;
static uint32_t g_held, g_tapped;
static bool g_open, g_focus = true;
// Hidden: for timing runs. No window on screen, no focus, no Dock icon, no sound.
static bool g_hidden;
// The longest waits in br_present, in seconds, for the timing report.
static double g_wait_gpu, g_wait_screen;

@implementation BrDelegate
- (void)windowWillClose:(NSNotification *)n { g_open = false; }
- (void)windowDidResignKey:(NSNotification *)n { g_held = 0; g_focus = false; }
- (void)windowDidBecomeKey:(NSNotification *)n { g_focus = true; }
@end

static NSString *const kShader = @
"#include <metal_stdlib>\n"
"using namespace metal;\n"
"struct V { float4 p [[position]]; float2 uv; };\n"
"struct U { float2 scale; float2 src; float crt; float hurt; };\n"
"vertex V vs(uint i [[vertex_id]], constant U &u [[buffer(0)]]) {\n"
"  float2 q = float2((i << 1) & 2, i & 2); V o;\n"
"  o.p = float4((q * 2 - 1) * u.scale, 0, 1); o.uv = float2(q.x, 1 - q.y); return o; }\n"
"fragment float4 fs(V in [[stage_in]], constant U &u [[buffer(0)]], texture2d<float> t [[texture(0)]]) {\n"
"  constexpr sampler s(filter::linear, address::clamp_to_edge);\n"
"  if (any(in.uv < 0) || any(in.uv > 1)) return float4(0, 0, 0, 1);\n"
// Sharp pixels at any window size: blend only across the one screen pixel that straddles two texels.
"  float2 px = in.uv * u.src, w = fwidth(px), f = fract(px);\n"
"  float2 uv = (floor(px) + clamp(f / w, 0, .5) + clamp((f - 1) / w + .5, 0, .5)) / u.src;\n"
"  float3 c = t.sample(s, uv).rgb, b = 0; float n = 0;\n"
"  for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) {\n"
"    float g = exp(-float(x * x + y * y) * .3); float3 k = t.sample(s, in.uv + float2(x, y) * 3.0 / u.src).rgb;\n"
"    b += max(k - .52, 0) * g; n += g; }\n"
"  c += b / n * 1.05;\n"
"  float2 d = in.uv - .5; float edge = dot(d, d);\n"
"  if (u.crt > 0) { float3 a = t.sample(s, uv + d * edge * .012).rgb; c.r = mix(c.r, max(c.r, a.r), .6); c *= .90 + .14 * sin(fract(px.y * .5) * 3.14159); c *= 1 - edge * .55; }\n"
"  c = mix(c, float3(c.r + .35, c.g * .3, c.b * .3), saturate(u.hurt * edge * 2.4));\n"
"  return float4(c, 1); }\n";

static uint32_t bit_for(uint16_t code) {
    switch (code) {
        case 123: case 0: return KEY_LEFT;          // left, A
        case 124: case 2: return KEY_RIGHT;         // right, D
        case 126: case 13: return KEY_UP;           // up, W
        case 125: case 1: return KEY_DOWN;          // down, S
        case 49: case 6: return KEY_FIRE | KEY_START; // space, Z
        case 7: case 14: return KEY_NOVA;           // X, E
        case 53: case 35: return KEY_PAUSE;         // esc, P
        case 36: return KEY_START;                  // return
        case 18: return KEY_SHAKE;
        case 19: return KEY_FLASH;
        case 20: return KEY_HITSTOP;
        case 21: return KEY_CRT;
        case 23: return KEY_GORE;
        case 22: return KEY_GLASS;
        case 26: return KEY_LIGHT;
        case 48: return KEY_MENU;                   // tab
        case 46: return KEY_MUTE;                   // M
        case 17: return KEY_SLOW;                   // T: slow motion, to inspect effects
        default: return 0;
    }
}

uint32_t br_open(uint32_t w, uint32_t h, uint32_t scale, uint32_t hidden) {
    @autoreleasepool {
        g_hidden = hidden;
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:g_hidden ? NSApplicationActivationPolicyProhibited : NSApplicationActivationPolicyRegular];
        NSMenu *bar = [NSMenu new], *app = [NSMenu new];
        NSMenuItem *item = [NSMenuItem new];
        [bar addItem:item];
        [app addItemWithTitle:@"Full Screen" action:@selector(toggleFullScreen:) keyEquivalent:@"f"];
        [app addItemWithTitle:@"Quit" action:@selector(performClose:) keyEquivalent:@"q"];
        item.submenu = app;
        NSApp.mainMenu = bar;
        g_device = MTLCreateSystemDefaultDevice();
        if (!g_device) return 0;
        NSRect vis = NSScreen.mainScreen.visibleFrame;
        CGFloat s = MIN((CGFloat)scale, MIN(vis.size.width / w, (vis.size.height - 28) / h));
        g_window = [[NSWindow alloc] initWithContentRect:NSMakeRect(0, 0, w * s, h * s)
            styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskClosable | NSWindowStyleMaskResizable | NSWindowStyleMaskMiniaturizable
            backing:NSBackingStoreBuffered defer:NO];
        g_window.releasedWhenClosed = NO;
        g_window.title = @"BLOOD RUN";
        g_window.backgroundColor = NSColor.blackColor;
        g_window.collectionBehavior = NSWindowCollectionBehaviorFullScreenPrimary;
        g_delegate = [BrDelegate new];
        g_window.delegate = g_delegate;
        g_view = [[BrView alloc] initWithFrame:NSMakeRect(0, 0, w * s, h * s)];
        g_view.wantsLayer = YES;
        g_window.contentView = g_view;
        CAMetalLayer *layer = (CAMetalLayer *)g_view.layer;
        layer.device = g_device;
        layer.pixelFormat = MTLPixelFormatBGRA8Unorm;
        // Now and then nextDrawable blocks for its full one-second timeout. It did with two buffers and, less
        // often, with three; the cause is not known. main.blood reports it when the game closes.
        layer.maximumDrawableCount = 3;
        g_queue = [g_device newCommandQueue];
        NSError *err = nil;
        id<MTLLibrary> lib = [g_device newLibraryWithSource:kShader options:nil error:&err];
        if (!lib) { NSLog(@"shader: %@", err); return 0; }
        MTLRenderPipelineDescriptor *pd = [MTLRenderPipelineDescriptor new];
        pd.vertexFunction = [lib newFunctionWithName:@"vs"];
        pd.fragmentFunction = [lib newFunctionWithName:@"fs"];
        pd.colorAttachments[0].pixelFormat = MTLPixelFormatBGRA8Unorm;
        g_pipe = [g_device newRenderPipelineStateWithDescriptor:pd error:&err];
        if (!g_pipe) { NSLog(@"pipeline: %@", err); return 0; }
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:w height:h mipmapped:NO];
        for (int i = 0; i < 3; i++) g_tex[i] = [g_device newTextureWithDescriptor:td];
        g_frames = dispatch_semaphore_create(2);
        [g_window center];
        // A hidden window is never put on the screen, and its app is of the kind that cannot become active
        if (!g_hidden) {
            [g_window makeKeyAndOrderFront:nil];
            [g_window makeFirstResponder:g_view];
            [NSApp finishLaunching];
            [NSApp activateIgnoringOtherApps:YES];
        }
        g_open = true;
        return 1;
    }
}

static uint32_t pad_bits(void) {
    GCExtendedGamepad *p = GCController.current.extendedGamepad;
    if (!p) return 0;
    uint32_t b = 0;
    float x = p.leftThumbstick.xAxis.value, y = p.leftThumbstick.yAxis.value;
    if (x < -.35f || p.dpad.left.pressed) b |= KEY_LEFT;
    if (x > .35f || p.dpad.right.pressed) b |= KEY_RIGHT;
    if (y > .35f || p.dpad.up.pressed) b |= KEY_UP;
    if (y < -.35f || p.dpad.down.pressed) b |= KEY_DOWN;
    if (p.buttonA.pressed || p.rightTrigger.pressed) b |= KEY_FIRE;
    if (p.buttonB.pressed || p.buttonX.pressed || p.leftTrigger.pressed) b |= KEY_NOVA;
    if (p.leftShoulder.pressed || p.rightShoulder.pressed) b |= KEY_PRECISE;
    if (p.buttonOptions.pressed) b |= KEY_MENU;
    if (p.buttonMenu.pressed) b |= KEY_START | KEY_PAUSE;
    return b;
}

// Drains window events. Returns 0 once the window has closed.
uint32_t br_poll(void) {
    @autoreleasepool {
        NSEvent *e;
        while ((e = [NSApp nextEventMatchingMask:NSEventMaskAny untilDate:nil inMode:NSDefaultRunLoopMode dequeue:YES])) {
            if (e.type == NSEventTypeFlagsChanged) {
                // Shift sends no key events of its own
                if (e.modifierFlags & NSEventModifierFlagShift) g_held |= KEY_PRECISE; else g_held &= ~KEY_PRECISE;
            }
            bool command = (e.modifierFlags & NSEventModifierFlagCommand) != 0;
            if (e.type == NSEventTypeKeyDown && !command) {
                uint32_t bit = bit_for(e.keyCode);
                if (!e.isARepeat) g_tapped |= bit;
                g_held |= bit;
                continue;
            }
            if (e.type == NSEventTypeKeyUp) { g_held &= ~bit_for(e.keyCode); }
            [NSApp sendEvent:e];
        }
        return g_open ? 1 : 0;
    }
}

uint32_t br_worst_gpu_us(void) { return g_wait_gpu * 1e6; }
uint32_t br_worst_screen_us(void) { return g_wait_screen * 1e6; }

uint32_t br_focused(void) { return g_focus ? 1 : 0; }

// Keys held now, plus any tapped and released since the last call, so a fast tap is never lost.
uint32_t br_keys(void) {
    uint32_t k = g_held | g_tapped | pad_bits();
    g_tapped = 0;
    return k;
}

// Shows a BGRA framebuffer. Blocks until the display is ready for the next frame.
void br_present(const uint32_t *px, size_t len, uint32_t w, uint32_t h, uint32_t crt, float hurt) {
    if (len < (size_t)w * h || !g_open) return;
    @autoreleasepool {
        CAMetalLayer *layer = (CAMetalLayer *)g_view.layer;
        CGFloat bs = g_window.backingScaleFactor;
        CGSize want = CGSizeMake(g_view.bounds.size.width * bs, g_view.bounds.size.height * bs);
        if (!CGSizeEqualToSize(layer.drawableSize, want)) { layer.contentsScale = bs; layer.drawableSize = want; }
        if (!g_hidden && !(g_window.occlusionState & NSWindowOcclusionStateVisible)) { usleep(8000); return; }
        double t0 = CACurrentMediaTime();
        dispatch_semaphore_wait(g_frames, DISPATCH_TIME_FOREVER);
        double t1 = CACurrentMediaTime();
        id<MTLTexture> tex = g_tex[g_tex_i++ % 3];
        [tex replaceRegion:MTLRegionMake2D(0, 0, w, h) mipmapLevel:0 withBytes:px bytesPerRow:w * 4];
        id<CAMetalDrawable> d = [layer nextDrawable];
        g_wait_gpu = MAX(g_wait_gpu, t1 - t0);
        g_wait_screen = MAX(g_wait_screen, CACurrentMediaTime() - t1);
        if (!d) { dispatch_semaphore_signal(g_frames); return; }
        struct { float sx, sy, w, h, crt, hurt; } u;
        float win = want.width / want.height, src = (float)w / h;
        u.sx = win > src ? src / win : 1; u.sy = win > src ? 1 : win / src;
        u.w = w; u.h = h; u.crt = crt; u.hurt = hurt;
        MTLRenderPassDescriptor *rp = [MTLRenderPassDescriptor new];
        rp.colorAttachments[0].texture = d.texture;
        rp.colorAttachments[0].loadAction = MTLLoadActionClear;
        rp.colorAttachments[0].clearColor = MTLClearColorMake(0, 0, 0, 1);
        id<MTLCommandBuffer> cb = [g_queue commandBuffer];
        id<MTLRenderCommandEncoder> en = [cb renderCommandEncoderWithDescriptor:rp];
        [en setRenderPipelineState:g_pipe];
        [en setVertexBytes:&u length:sizeof u atIndex:0];
        [en setFragmentBytes:&u length:sizeof u atIndex:0];
        [en setFragmentTexture:tex atIndex:0];
        [en drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
        [en endEncoding];
        dispatch_semaphore_t sem = g_frames;
        [cb addCompletedHandler:^(id<MTLCommandBuffer> b) { dispatch_semaphore_signal(sem); }];
        [cb presentDrawable:d];
        [cb commit];
    }
}

// Sound: Blood writes interleaved stereo floats, the audio thread reads them. One writer, one reader.
#define RING 16384u // stereo frames, a power of two
static float g_ring[RING * 2];
static _Atomic uint32_t g_write, g_read;
static AudioUnit g_unit;

static OSStatus fill(void *ctx, AudioUnitRenderActionFlags *fl, const AudioTimeStamp *ts, UInt32 bus, UInt32 n, AudioBufferList *io) {
    float *out = io->mBuffers[0].mData;
    uint32_t r = atomic_load_explicit(&g_read, memory_order_relaxed);
    uint32_t have = atomic_load_explicit(&g_write, memory_order_acquire) - r;
    uint32_t m = MIN(n, have);
    for (uint32_t i = 0; i < m; i++) {
        uint32_t k = ((r + i) & (RING - 1)) * 2;
        out[i * 2] = g_ring[k]; out[i * 2 + 1] = g_ring[k + 1];
    }
    memset(out + m * 2, 0, (n - m) * 8);
    if (g_hidden) memset(out, 0, n * 8);
    atomic_store_explicit(&g_read, r + m, memory_order_release);
    return noErr;
}

uint32_t br_audio_open(uint32_t rate) {
    AudioComponentDescription d = { kAudioUnitType_Output, kAudioUnitSubType_DefaultOutput, kAudioUnitManufacturer_Apple, 0, 0 };
    AudioComponent c = AudioComponentFindNext(NULL, &d);
    if (!c || AudioComponentInstanceNew(c, &g_unit)) return 0;
    AudioStreamBasicDescription f = { rate, kAudioFormatLinearPCM, kAudioFormatFlagIsFloat | kAudioFormatFlagIsPacked, 8, 1, 8, 2, 32, 0 };
    AURenderCallbackStruct cb = { fill, NULL };
    if (AudioUnitSetProperty(g_unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 0, &f, sizeof f)) return 0;
    if (AudioUnitSetProperty(g_unit, kAudioUnitProperty_SetRenderCallback, kAudioUnitScope_Input, 0, &cb, sizeof cb)) return 0;
    if (AudioUnitInitialize(g_unit)) return 0;
    return AudioOutputUnitStart(g_unit) == noErr;
}

uint32_t br_audio_queued(void) { return atomic_load(&g_write) - atomic_load(&g_read); }

void br_audio_push(const float *s, size_t floats) {
    uint32_t w = atomic_load_explicit(&g_write, memory_order_relaxed);
    uint32_t room = RING - (w - atomic_load_explicit(&g_read, memory_order_acquire));
    uint32_t n = MIN((uint32_t)(floats / 2), room);
    for (uint32_t i = 0; i < n; i++) {
        uint32_t k = ((w + i) & (RING - 1)) * 2;
        g_ring[k] = s[i * 2]; g_ring[k + 1] = s[i * 2 + 1];
    }
    atomic_store_explicit(&g_write, w + n, memory_order_release);
}

// macOS keeps large freed blocks reserved for the program that freed them, and composing the songs frees
// hundreds of megabytes. Only an environment variable turns that off, and it is read at launch, so the
// first launch sets it and starts the same program again in its place. If macOS ever drops the variable,
// the game just uses more memory. Call it before anything else.
void br_keep_memory_small(void) {
    if (getenv("MallocLargeCache")) return;
    setenv("MallocLargeCache", "0", 1);
    char path[4096];
    uint32_t len = sizeof path;
    if (_NSGetExecutablePath(path, &len) == 0) execv(path, *_NSGetArgv());
}

// Makes the program's own folder the current one, so its files are found wherever it was started from.
void br_go_home(void) {
    char path[4096], real[4096];
    uint32_t len = sizeof path;
    if (_NSGetExecutablePath(path, &len) != 0 || !realpath(path, real)) return;
    char *slash = strrchr(real, '/');
    if (slash) { *slash = 0; chdir(real); }
}

void br_close(void) {
    if (g_unit) { AudioOutputUnitStop(g_unit); AudioComponentInstanceDispose(g_unit); g_unit = NULL; }
    [g_window close];
}
