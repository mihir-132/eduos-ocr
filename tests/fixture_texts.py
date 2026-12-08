"""Ground-truth text for the SAMPLE fixtures (authored for testing; not instructor data).

Hindi and Gujarati sentences were written by the build assistant and should be proof-read
by a native reader before being used for anything but pipeline testing.
"""

EN_PAGES = [
    [  # page 1 - definitions + explicit Q&A
        "Chapter 3: Matter and Energy",
        "",
        "Photosynthesis is defined as the process by which green plants prepare",
        "food using sunlight, water and carbon dioxide.",
        "Force refers to a push or a pull acting on an object.",
        "",
        "Question: What is the SI unit of force?",
        "Answer: The SI unit of force is the newton.",
    ],
    [  # page 2 - flags: missing answer, diagram, worked explanation
        "Exercise 3.1",
        "",
        "Q1. Name the gas released during photosynthesis. Ans: Oxygen is released during",
        "photosynthesis.",
        "Q2. Draw a labelled diagram of a plant cell. Ans: A plant cell has a cell wall,",
        "a cell membrane, a nucleus and chloroplasts.",
        "Q3. Derive the equation v = u + at. Ans: Starting from a = (v - u)/t we get v = u + at.",
        "Q4: Which organ pumps blood in the human body?",
    ],
    [  # page 3 - duplicate Q&A and a table-like layout
        "Revision",
        "",
        "Question: What is the SI unit of force?",
        "Answer: The SI unit of force is the newton.",
        "",
        "Metal | Symbol | Valency",
        "Sodium | Na | 1",
        "Calcium | Ca | 2",
        "Aluminium | Al | 3",
    ],
]

HI_PAGES = [
    [
        "अध्याय 2: बल और गति",
        "",
        "प्रकाश संश्लेषण वह प्रक्रिया है जिसमें हरे पौधे सूर्य के प्रकाश की",
        "उपस्थिति में अपना भोजन बनाते हैं।",
        "जिस बल के कारण वस्तुएँ पृथ्वी की ओर गिरती हैं, उसे गुरुत्वाकर्षण कहते हैं।",
        "",
        "प्रश्न: भारत की राजधानी क्या है?",
        "उत्तर: भारत की राजधानी नई दिल्ली है।",
        "प्रश्न: सूर्य किस प्रकार का तारा है?",
    ],
]

GU_PAGES = [
    [
        "પ્રકરણ 2: બળ અને ગતિ",
        "",
        "પ્રકાશસંશ્લેષણ એટલે લીલા છોડ સૂર્યપ્રકાશની હાજરીમાં પોતાનો ખોરાક",
        "બનાવવાની પ્રક્રિયા.",
        "જે બળને કારણે વસ્તુઓ પૃથ્વી તરફ પડે છે, તેને ગુરુત્વાકર્ષણ કહેવાય છે.",
        "",
        "પ્રશ્ન: ભારતની રાજધાની કઈ છે?",
        "જવાબ: ભારતની રાજધાની નવી દિલ્હી છે.",
    ],
]

# Clean text used for OCR ground truth (single scanned page per language).
EN_SCAN = EN_PAGES[0]
HI_SCAN = HI_PAGES[0][:-1]
GU_SCAN = GU_PAGES[0]
GARBLED_LAYER = "\ufffd" * 40 + " " + "\ufffd" * 30
