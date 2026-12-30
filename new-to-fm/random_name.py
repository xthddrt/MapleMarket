"""A made-up character name with no house style (owner, 2026-12-30: "the new account names ... are all the same ... its not
random its all like two words and kettle tea, comet, idk some fern some same combinations"). Until then every new character
was two words from one list of 30 (LanternComet, OtterMuffin): 870 names, all one look.

Each name takes one of several shapes, picked at random, from a large vocabulary of unrelated themes and from syllables that
make no word at all, in a random case (MangoFox, mangofox, Mangofox, mangoFox, NOVA). Letters only, 4 to 12 of them (the game's
rule: new-to-fm/create_character.py ok_name).

    python new-to-fm/random_name.py [N]     N made-up names, one per line (default 20)
"""
import random
import re
import sys

_rng = random.SystemRandom()

# Short words from many unrelated themes (games, music, food, places, animals, things, moods, myth, space, sports, verbs).
WORDS = """
ace aero alto amber angel apex arc arrow ash astro atlas aura axel bandit banjo bard basil bass beam bear berry bingo blade
blaze bliss blitz bloom blue bolt boom boss bravo brew brick bronze buck bunny byte cactus cake camo candy cane canyon cargo
cash chai chaos charm chef cherry chess chill chip cider cinna cliff cloud coast cobra coco code cola comet coral corn cosmo
cozy crane crash crisp crow crown cub cuddle cyber daisy dash dawn delta derby dew diesel dino disco dizzy doc dodge dojo
dolly donut dove draco drift drum dune dusk dust echo eclipse edge elk elm emo envy epic fable falcon fang fizz flash flint
flip flux foggy fox frost fudge funk fury fuzzy gala gecko gem ghost giga ginger glitch glow gnome gold golem grape gravy
grim grit guava gummy gust halo havoc hawk haze hero hex hiro holly honey hoop hop husky hyper ice icon indie ink iris iron
ivy jade jam jazz jelly jet jinx joker jolly juice jumbo karma kazoo keen kiwi knight koala kobe koi kong lava lazy legend
lemon leo lime lion lofi loki loop lotus lucky luna lunar lynx mac mage mango mars mask matcha maze mecha mellow melon meme
mesa metro mid mild milo mint misty mocha mojo mono moon mouse mud mystic nacho neo neon nerd nimbus ninja noble nomad noodle
nova nugget nyx oasis ocean odin olive omega onyx opal orbit orca owl ozone panda papaya pastel peach peanut pepper phantom
pho pilot pine pixel pizza plasma plum polar pony pop prism prime pug pulse puma punk quartz quest quick radar rally ramen
raptor raven rebel reef retro rex rhino riddle riot ripple robo rocket rogue ronin rose ruby rune rusty saber sage sakura
salsa salt sandy savage scout shadow shark sherbet shiba shiny sky slate slick sloth smoky snack snow solar sonic soul
spark sparrow spice spike spud squid star steel stormy sugar sumo sunny surf swift taco talon tango tank taro thunder tiger
titan toast tofu topaz turbo tux ultra umbra vapor velvet venom vibe viper vivid volt vortex waffle wasabi wave whisky wild
willow wisp wolf yeti yoga yolo yuki yuzu zap zen zero zest zigzag zinc zippy zodiac zoom
""".split()

ONSETS = "b c d f g h j k l m n p r s t v w y z br ch cr dr fl gr kr pr sh st th tr vr zh".split()
VOWELS = "a e i o u a e i o y ai ae ia io ou ei".split()
CODAS = [""] * 6 + "n r s l x th k m sh ll nn ss".split()
TAILS = "o y ie i a er ix us os an en ito ina ster ly zy ka ko".split()


def _syllables(k):
    return "".join(_rng.choice(ONSETS) + _rng.choice(VOWELS) + _rng.choice(CODAS) for _ in range(k))


def _shape():
    """The name's parts (joined with no space), in one of several shapes."""
    w = lambda: _rng.choice(WORDS)
    shapes = [
        lambda: [_syllables(_rng.choice((2, 2, 3)))],                        # Kavoren, zelith: no word at all
        lambda: [_syllables(1) + _rng.choice(TAILS)],                         # Drenko, Shaily
        lambda: [w() + _rng.choice(TAILS)],                                    # Mochito, Ravenly
        lambda: [w(), w()],                                                    # two words, any themes
        lambda: [w(), _syllables(1)],                                          # NyxTorn, gummyvel
        lambda: [_syllables(1), w()],                                          # BraFox
        lambda: [_syllables(2), w()],                                          # KelvaroFox
        lambda: [_rng.choice(("x", "its", "mr", "lil", "the", "im", "oh", "yo", "sir", "dj")), w()],   # xRaven, ItsMango
        lambda: [w() + _rng.choice(("x", "z", "ie", "o", "ee", "kun", "chan", "san", "zz"))],        # Cobrax, tofuchan
    ]
    return _rng.choice(shapes)()


def _case(parts):
    r = _rng.random()
    if r < 0.40:
        return "".join(p.capitalize() for p in parts)          # MangoFox
    if r < 0.62:
        return "".join(parts).lower()                           # mangofox
    if r < 0.80:
        return "".join(parts).capitalize()                      # Mangofox
    if r < 0.92:
        return parts[0].lower() + "".join(p.capitalize() for p in parts[1:])   # mangoFox
    s = "".join(parts)
    return s.upper() if len(s) <= 6 else s.capitalize()         # NOVA


def made_name():
    """One made-up name: letters only, 4 to 12 of them."""
    while True:
        parts = [re.sub(r"[^a-z]", "", p.lower()) for p in _shape()]
        if 4 <= sum(map(len, parts)) <= 12:
            return _case(parts)


def made_names(n):
    """n different made-up names."""
    out = []
    while len(out) < n:
        m = made_name()
        if m.lower() not in {o.lower() for o in out}:
            out.append(m)
    return out


if __name__ == "__main__":
    print("\n".join(made_names(int(sys.argv[1]) if len(sys.argv) > 1 else 20)))
