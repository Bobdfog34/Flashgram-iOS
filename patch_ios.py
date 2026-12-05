"""Patch upstream Telegram-iOS master into Flashgram: custom DC, RSA, Russian,
companion duck on by default, Flashgram branding. Run from the repo root.
"""
import pathlib, re, sys

root = pathlib.Path(sys.argv[1])
pem_path = pathlib.Path(sys.argv[2])
ip = sys.argv[3] if len(sys.argv) > 3 else "89.169.12.230"
port = sys.argv[4] if len(sys.argv) > 4 else "2398"

pem = pem_path.read_text(encoding="utf-8").strip()
pem_lines = pem.splitlines()
# Produce a concatenated C string literal for Objective-C.
pem_c = '    @"' + '\\n"\n    @"'.join(line.replace('"', '\\"') for line in pem_lines) + '"'


def read(p):
    return (root / p).read_text(encoding="utf-8")


def write(p, t):
    (root / p).write_text(t, encoding="utf-8")


def sub(pattern, repl, text, count=1, flags=0):
    t, n = re.subn(pattern, repl, text, count=count, flags=flags)
    assert n == count, "pattern not found: %r (got %d)" % (pattern[:70], n)
    return t


# 1. Datacenter + port + lang pack
p = "submodules/TelegramCore/Sources/Network/Network.swift"
t = read(p)
# Replace the whole seedAddressList declaration + if/else + for loop, robust to whitespace.
m = re.search(r'[ \t]*let seedAddressList: \[Int: \[String\]\]\s*if testingEnvironment \{.*?\n\s*for \(id, ips\) in seedAddressList \{', t, re.S)
assert m, "seed block not found"
indent = re.match(r'[ \t]*', m.group(0)).group(0)
new_seed = (
    indent + 'let seedAddressList: [Int: [String]] = [2: ["' + ip + '"]]\n\n'
    + indent + 'for (id, ips) in seedAddressList {'
)
t = t[:m.start()] + new_seed + t[m.end():]
# Port 443 -> custom port inside MTDatacenterAddress construction.
t = sub(r'(MTDatacenterAddress\(ip: \$0, port: )443(,)', r'\g<1>' + port + r'\g<2>', t)
# Disable backup address discovery so the app can't learn official DCs.
t = sub(r'(context\.setDiscoverBackupAddressListSignal\()MTBackupAddressSignals\.fetchBackupIps\([^;]*?\)\)', r'\1Signal.never())', t)
# Russian lang pack default.
t = sub(r'withUpdatedLangPackCode\(languageCode \?\? "en"\)', 'withUpdatedLangPackCode(languageCode ?? "ru")', t)
write(p, t)
print("patched Network.swift: DC=%s:%s, backup discovery off, lang=ru" % (ip, port))

# 2. RSA public key (production + testing both, to be safe)
p = "submodules/MtProtoKit/Sources/MTDatacenterAuthMessageService.m"
t = read(p)


def replace_key_block(text, label):
    pattern = r'(' + label + r' = @\[\n)(.*?)(\n        \] ;|\n        \];)'
    m = re.search(pattern, text, re.S)
    assert m, "key block not found: " + label
    block = (
        '    [[MTDatacenterAuthPublicKey alloc] initWithPublicKey:@"-----BEGIN RSA PUBLIC KEY-----\\n"\n'
        + pem_c
        + '\n    ]'
    )
    return text[:m.start(2)] + block + text[m.end(2):]


t = replace_key_block(t, "productionPublicKeys")
t = replace_key_block(t, "testingPublicKeys")
write(p, t)
print("patched RSA keys in MTDatacenterAuthMessageService.m")

# 3. Companion duck ON
p = "submodules/TelegramUI/Sources/ChatControllerNode.swift"
t = read(p)
t = sub(r'isCompanionAvailable: Bool = false', 'isCompanionAvailable: Bool = true', t)
write(p, t)
p = "submodules/TelegramUIPreferences/Sources/ExperimentalUISettings.swift"
t = read(p)
t = sub(r'chatCompanion: false,', 'chatCompanion: true,', t)
write(p, t)
p = "submodules/CompanionRenderer/BUILD"
t = read(p)
t = sub(r'(objc_library\(\n    name = "CompanionRenderer",\n)', r'\1    data = [":CompanionResources"],\n', t)
write(p, t)
p = "submodules/DebugSettingsUI/Sources/DebugController.swift"
t = read(p)
t = sub(r'(// The chat companion is off for now \(`ChatControllerNode\.isCompanionAvailable`\), so its switch is not offered\.\n)', r'\1        entries.append(.chatCompanion(experimentalSettings.chatCompanion))\n', t)
write(p, t)
print("patched companion duck: available + default on + resources bundled + debug switch")

# 4. Russian presentation strings fallback
p = "submodules/TelegramPresentationData/Sources/DefaultPresentationStrings.swift"
t = read(p)
t = sub(r'forResource: "Localizable", ofType: "strings", inDirectory: nil, forLocalization: "en"', 'forResource: "Localizable", ofType: "strings", inDirectory: nil, forLocalization: "ru"', t)
write(p, t)
p = "submodules/TelegramCore/Sources/State/ManagedLocalizationUpdatesOperations.swift"
t = read(p)
t = sub(r'languageCode: "en", localizedName: "English"', 'languageCode: "ru", localizedName: "Russian"', t, count=2)
write(p, t)
print("patched default language to ru")

# 5. Branding
p = "Telegram/BUILD"
t = read(p)
# Replace only CFBundleDisplayName strings (not other "Telegram" literals).
t = sub(r'(<key>CFBundleDisplayName</key>\s*<string>)Telegram(</string>)', r'\g<1>Flashgram\g<2>', t, count=2)
write(p, t)
print("patched display name -> Flashgram")


# 6. Flashgram wallet card + Major verification badge -----------------------
# The server already sends `wallet_card` and `bot_verification_icon` in the TL
# objects. iOS has all the native renderers; only thresholds/gates differ from
# our Android build, so align them here.

# 6a. Profile header: show the Gram wallet card at ANY positive balance
# (upstream hides it below 0.1 Gram = 100_000_000 nano).
p = "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoHeaderNode.swift"
t = read(p)
t = sub(r'let currentWalletBalance: Int64\?\n(\s*)if !self\.isSettings, let balance = \(screenData\?\.cachedData as\? CachedUserData\)\?\.walletCard\?\.balance, balance >= 100_000_000 \{',
        'let currentWalletBalance: Int64?\n\\1if !self.isSettings, let balance = (screenData?.cachedData as? CachedUserData)?.walletCard?.balance, balance > 0 {', t)
write(p, t)
print("patched wallet card threshold in profile header")

# 6b. Profile v2 snapshot: same threshold for the balance pill.
p = "submodules/TelegramUI/Components/PeerInfo/ProfileModel/Sources/ProfileContent.swift"
t = read(p)
t = sub(r'profileShowsWalletBalance', 'profileShowsWalletBalance', t)  # existence check
# find the gate function body and relax the 100_000_000 threshold
t = t.replace('balance >= 100_000_000', 'balance > 0')
write(p, t)
print("patched wallet card threshold in profile v2")

# 6c. Major verification: the server sets `bot_verification_icon` on users and
# channels. iOS maps it to `verificationIconFileId` and already renders the icon
# when present. Make sure a verified peer's badge is always shown (upstream can
# hide the credibility icon for own profile / settings) and that the custom
# verification icon takes priority over the generic check.
p = "submodules/TelegramUI/Components/PeerInfo/PeerInfoScreen/Sources/PeerInfoHeaderNode.swift"
t = read(p)
# The default branch resets credibilityIcon to .none; keep .verified when the
# peer carries our custom verification icon (Major).
t = sub(r'if peer\.isVerified \{\n(\s*)credibilityIcon = \.verified\n(\s*)\}\n(\s*)if let verificationIconFileId = peer\.verificationIconFileId \{',
        'if peer.isVerified {\n\\1credibilityIcon = .verified\n\\2}\n\\3if let verificationIconFileId = peer.verificationIconFileId {\n\\3    credibilityIcon = .verified', t)
write(p, t)
print("patched Major verified badge in profile header")

# 6d. Chat list: same Major badge behaviour next to names.
p = "submodules/ChatListUI/Sources/Node/ChatListItem.swift"
t = read(p)
t = t.replace('if peer.isVerified {\n                    currentCredibilityIconContent = .verified', 'if peer.isVerified || peer.verificationIconFileId != nil {\n                    currentCredibilityIconContent = .verified')
write(p, t)
print("patched Major verified badge in chat list")


# 7. Fix WebRTC nullability incompatibility with the selected Clang/Xcode:
#    '_Nonnull' cannot be applied to scoped_refptr<T> (a class type).
p = "third-party/webrtc/webrtc/api/make_ref_counted.h"
t = read(p)
t = t.replace("_Nonnull scoped_refptr<", "scoped_refptr<")
t = t.replace("scoped_refptr<T> _Nonnull", "scoped_refptr<T>")
write(p, t)
print("patched WebRTC make_ref_counted.h nullability")

print("DONE: Flashgram iOS patched")
