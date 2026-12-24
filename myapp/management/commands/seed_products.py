import os
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from PIL import Image, UnidentifiedImageError

from myapp.models import Product, USER


NEW_PRODUCTS = [
    # --- CHAIRS (+3 => 4 total) ---
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'chair',
        'pname': 'Emerald Velvet Wingback Armchair',
        'pprice': 11999,
        'stock': 9,
        'material': 'Tufted Velvet & Solid Walnut',
        'dimensions': '78cm x 82cm x 104cm',
        'image': 'products/velvet-accent-armchair.png',
        'pdesc': 'A statement emerald green wingback armchair upholstered in plush diamond-tufted velvet with sculpted tapered walnut legs. Ideal as a reading corner centerpiece or refined living room accent.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'chair',
        'pname': 'Aero Ergonomic Mesh Office Chair',
        'pprice': 14499,
        'stock': 12,
        'material': 'Breathable Mesh & Brushed Aluminum',
        'dimensions': '68cm x 66cm x 122cm',
        'image': 'products/ergonomic-mesh-office-chair.png',
        'pdesc': 'High-back ergonomic task chair engineered for long workdays with breathable mesh tensioning, contoured lumbar support, adjustable headrest, padded armrests, and a sturdy aluminum caster base.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'chair',
        'pname': 'Aalto Ivory Boucle Lounge Chair',
        'pprice': 13499,
        'stock': 6,
        'material': 'Boucle Fabric & Pale Ash Wood',
        'dimensions': '74cm x 76cm x 72cm',
        'image': 'products/ivory-boucle-lounge-chair.png',
        'pdesc': 'Low-slung Scandinavian lounge chair featuring tactile curved ivory boucle cushions nestled inside a smooth bent ash wood frame for warm, airy minimalism.',
    },

    # --- SOFAS (+3 => 4 total) ---
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'sofa',
        'pname': 'Nordic Oatmeal Linen 3-Seater Sofa',
        'pprice': 34999,
        'stock': 5,
        'material': 'Woven Linen & Solid Oak',
        'dimensions': '218cm x 90cm x 84cm',
        'image': 'products/nordic-linen-3seater-sofa.png',
        'pdesc': 'Tailored three-seater straight sofa dressed in breathable oatmeal linen with feather-blend back cushions, slim track arms, and warm tapered oak legs.',
    },
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'sofa',
        'pname': 'Kanso Charcoal L-Shape Sectional Sofa',
        'pprice': 54999,
        'stock': 4,
        'material': 'Performance Fabric & Matte Steel',
        'dimensions': '275cm x 165cm x 82cm',
        'image': 'products/charcoal-lshape-sectional-sofa.png',
        'pdesc': 'Generous L-shaped chaise sectional built for relaxed family lounging, combining deep high-resilience foam seats, wide modern arms, and stain-resistant charcoal upholstery.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'sofa',
        'pname': 'Sienna Cognac Leather 2-Seater Loveseat',
        'pprice': 42999,
        'stock': 3,
        'material': 'Top-Grain Leather & Brass-Tipped Wood',
        'dimensions': '162cm x 86cm x 80cm',
        'image': 'products/cognac-leather-loveseat.png',
        'pdesc': 'Mid-century modern two-seater loveseat crafted with supple cognac leather, vertical channel stitching, cylindrical bolsters, and splayed legs tipped with brushed brass.',
    },

    # --- DINING (+3 => 3 total) ---
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'dining',
        'pname': 'Haveli Honey Oak 6-Seater Dining Set',
        'pprice': 48999,
        'stock': 4,
        'material': 'Solid Honey Oak',
        'dimensions': '180cm x 90cm x 76cm',
        'image': 'products/oak-6seater-dining-set.png',
        'pdesc': 'Family-sized rectangular dining table in warm matte-sealed honey oak, paired with six ergonomically angled slatted-back wooden chairs for everyday comfort.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'dining',
        'pname': 'Verona Round Marble 4-Seater Dining Set',
        'pprice': 52999,
        'stock': 3,
        'material': 'Carrara Marble, Steel & Fabric',
        'dimensions': '115cm dia x 75cm',
        'image': 'products/round-marble-4seater-dining-set.png',
        'pdesc': 'Sculptural round dining table topped with genuine veined Carrara marble on a fluted black pedestal base, accompanied by four curved beige upholstered chairs.',
    },
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'dining',
        'pname': 'Solstice Teak Dining Bench Set',
        'pprice': 44999,
        'stock': 5,
        'material': 'Solid Teak & Woven Rattan Cane',
        'dimensions': '195cm x 95cm x 76cm',
        'image': 'products/teak-dining-bench-set.png',
        'pdesc': 'Warm organic dining ensemble featuring a live-edge solid teak table paired with one full-length matching wooden bench and three airy rattan cane-back chairs.',
    },

    # --- TABLES (+4 => 5 total) ---
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'table',
        'pname': 'Mid-Century Walnut Oval Coffee Table',
        'pprice': 12499,
        'stock': 8,
        'material': 'Dark Walnut Wood',
        'dimensions': '120cm x 60cm x 42cm',
        'image': 'products/walnut-oval-coffee-table.png',
        'pdesc': 'Rounded oval coffee table crafted from rich dark walnut with a slatted lower shelf for magazines and remotes, grounded by classic splayed tapered legs.',
    },
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'table',
        'pname': 'Aura Marble & Brass Side Table',
        'pprice': 6999,
        'stock': 14,
        'material': 'White Marble & Antique Brass',
        'dimensions': '45cm dia x 55cm',
        'image': 'products/carrara-round-side-table.png',
        'pdesc': 'Compact sculptural sofa side table pairing a polished white marble disc top with a slender brushed antique brass tripod pedestal base.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'table',
        'pname': 'Kyoto Fluted Ash Console Table',
        'pprice': 15999,
        'stock': 6,
        'material': 'Solid Natural Ash Wood',
        'dimensions': '130cm x 36cm x 80cm',
        'image': 'products/fluted-entryway-console-table.png',
        'pdesc': 'Slim entryway or hallway console finished in natural matte ash featuring soft rounded edges and tactile fluted front storage drawers.',
    },
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'table',
        'pname': 'Orbit Smoked Glass Nesting Tables',
        'pprice': 10999,
        'stock': 10,
        'material': 'Tempered Glass & Black Steel',
        'dimensions': '80cm dia x 45cm / 60cm dia x 38cm',
        'image': 'products/nesting-glass-coffee-tables.png',
        'pdesc': 'Versatile pair of round nesting coffee tables featuring smoked tempered glass surfaces framed by minimalist matte black steel rings.',
    },

    # --- BEDS (+3 => 3 total) ---
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'bed',
        'pname': 'Haven King Upholstered Wingback Bed',
        'pprice': 38999,
        'stock': 4,
        'material': 'Woven Upholstery & Hardwood Frame',
        'dimensions': '212cm x 194cm x 128cm',
        'image': 'products/upholstered-king-wingback-bed.png',
        'pdesc': 'Hotel-inspired king-size bed upholstered in warm stone-grey woven fabric with a tall channel-tufted wingback headboard and sturdy silent slat support.',
    },
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'bed',
        'pname': 'Zenith Solid Teak Platform Bed',
        'pprice': 35999,
        'stock': 5,
        'material': 'Kiln-Dried Solid Teak',
        'dimensions': '210cm x 165cm x 96cm',
        'image': 'products/solid-teak-platform-bed.png',
        'pdesc': 'Low-profile Japanese-inspired queen platform bed built from kiln-dried solid teak featuring clean horizontal headboard slats and a recessed floating plinth base.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'bed',
        'pname': 'Breeze Queen Linen Storage Bed',
        'pprice': 41999,
        'stock': 3,
        'material': 'Beige Linen & Engineered Hardwood',
        'dimensions': '214cm x 168cm x 110cm',
        'image': 'products/storage-queen-drawer-bed.png',
        'pdesc': 'Space-saving queen storage bed wrapped in soft beige linen with smooth side drawers and deep concealed under-mattress storage for seasonal bedding.',
    },

    # --- WARDROBES (+3 => 3 total) ---
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'wardrobe',
        'pname': 'Atelier 3-Door Oak Wardrobe',
        'pprice': 32999,
        'stock': 5,
        'material': 'Natural Oak Veneer & Matte Metal',
        'dimensions': '150cm x 58cm x 205cm',
        'image': 'products/oak-3door-wardrobe.png',
        'pdesc': 'Tall three-door hinged wardrobe with soft-close doors, slender matte black vertical bar handles, internal hanging rails, and two full-width lower drawers.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'wardrobe',
        'pname': 'Verve Sliding Mirror Wardrobe',
        'pprice': 36999,
        'stock': 4,
        'material': 'Matte Laminate & Tempered Mirror',
        'dimensions': '160cm x 60cm x 210cm',
        'image': 'products/sliding-mirror-wardrobe.png',
        'pdesc': 'Space-efficient two-door sliding wardrobe finished in warm muted taupe with one full-length dressing mirror panel and quiet aluminum glide tracks.',
    },
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'wardrobe',
        'pname': 'Rattan Cane Japandi Closet Wardrobe',
        'pprice': 29999,
        'stock': 3,
        'material': 'Light Ash Wood & Natural Rattan Cane',
        'dimensions': '135cm x 54cm x 195cm',
        'image': 'products/open-cane-closet-wardrobe.png',
        'pdesc': 'Breathable Japandi wardrobe closet blending woven rattan cane cabinet doors with open side shelving for folded knitwear, bags, and accessories.',
    },

    # --- DESKS (+3 => 3 total) ---
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'desk',
        'pname': 'Monarch Walnut Executive Study Desk',
        'pprice': 24999,
        'stock': 6,
        'material': 'Dark Walnut, Leather & Brass',
        'dimensions': '155cm x 70cm x 76cm',
        'image': 'products/executive-walnut-study-desk.png',
        'pdesc': 'Substantial home-office executive desk in deep walnut featuring an integrated left filing pedestal with brushed brass pulls and a soft inset leather writing blotter.',
    },
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'desk',
        'pname': 'Birch Compact Scandinavian Writing Desk',
        'pprice': 11499,
        'stock': 11,
        'material': 'Solid Birchwood',
        'dimensions': '110cm x 55cm x 78cm',
        'image': 'products/compact-scandi-writing-desk.png',
        'pdesc': 'Tidy writing desk designed for compact bedrooms and study nooks, featuring angled birch legs, a raised rear ledge, and a built-in cable pass-through grommet.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'desk',
        'pname': 'Foundry Dual-Drawer Oak Home Desk',
        'pprice': 17999,
        'stock': 7,
        'material': 'Light Oak & Powder-Coated Steel',
        'dimensions': '140cm x 65cm x 75cm',
        'image': 'products/dual-drawer-oak-desk.png',
        'pdesc': 'Crisp architectural work desk uniting a thick light oak tabletop and two sleek floating drawers with industrial matte black steel trestle legs.',
    },

    # --- DECOR, STORAGE & LIGHTING (+5 => 5 total) ---
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'decor',
        'pname': 'Arbor Tall Arched Oak Bookshelf',
        'pprice': 21999,
        'stock': 5,
        'material': 'Natural White Oak',
        'dimensions': '90cm x 38cm x 195cm',
        'image': 'products/tall-arch-oak-bookshelf.png',
        'pdesc': 'Graceful arched display bookcase crafted from white oak with four spacious open shelving tiers above rounded double cabinet doors for concealed storage.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'decor',
        'pname': 'Tempo Slatted Tambour TV Unit',
        'pprice': 19999,
        'stock': 7,
        'material': 'Walnut Wood & Solid Ash Legs',
        'dimensions': '180cm x 42cm x 52cm',
        'image': 'products/midcentury-slatted-tv-unit.png',
        'pdesc': 'Low-profile mid-century media console engineered with smooth sliding vertical-slat tambour doors, generous AV compartments, and rear cable cutouts.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'decor',
        'pname': 'Gridline Floating Wall Shelf Unit',
        'pprice': 8499,
        'stock': 13,
        'material': 'Engineered Wood & Matte Black Steel',
        'dimensions': '105cm x 24cm x 90cm',
        'image': 'products/floating-industrial-wall-shelf.png',
        'pdesc': 'Asymmetrical four-tier wall-mounted display shelf pairing warm wood planks with slim black steel frames—ideal for books, plants, and sculptural ceramics.',
    },
    {
        'seller_email': 'jayesh@gmail.com',
        'pcategory': 'decor',
        'pname': 'Halo Brass Arc Floor Lamp',
        'pprice': 9499,
        'stock': 10,
        'material': 'Brushed Brass, Marble & Linen',
        'dimensions': '42cm dia x 172cm height',
        'image': 'products/brass-arc-floor-lamp.png',
        'pdesc': 'Graceful curved brushed brass arc lamp anchored by a solid white marble base and topped with a soft ivory linen drum shade casting warm ambient light.',
    },
    {
        'seller_email': 'pratik@gmail.com',
        'pcategory': 'decor',
        'pname': 'Breeze 4-Door Rattan Sideboard Cabinet',
        'pprice': 26999,
        'stock': 4,
        'material': 'Solid Teak & Woven Rattan Cane',
        'dimensions': '160cm x 44cm x 78cm',
        'image': 'products/woven-rattan-sideboard-cabinet.png',
        'pdesc': 'Low-profile dining or living room credenza crafted in warm natural teak with four airy woven rattan cane doors and adjustable interior shelving.',
    },
]


class Command(BaseCommand):
    help = 'Safely seed 27 unique Furni furniture products without modifying existing records or creating duplicates.'

    def handle(self, *args, **options):
        sellers = {
            u.email: u
            for u in USER.objects.filter(
                email__in={'pratik@gmail.com', 'jayesh@gmail.com'},
                usertype='seller',
                seller_status='approved',
                is_active=True,
            )
        }
        for required_email in ('pratik@gmail.com', 'jayesh@gmail.com'):
            if required_email not in sellers:
                raise CommandError(f'Required approved seller not found: {required_email}')

        # Verify all image files exist and are valid before touching DB
        seen_images = set()
        for item in NEW_PRODUCTS:
            rel_path = item['image']
            if rel_path in seen_images:
                raise CommandError(f'Duplicate image in seed list: {rel_path}')
            seen_images.add(rel_path)
            abs_path = os.path.join(settings.MEDIA_ROOT, rel_path.replace('/', os.sep))
            if not os.path.exists(abs_path):
                raise CommandError(f'Missing image file: {abs_path}')
            try:
                with Image.open(abs_path) as img:
                    img.verify()
            except (UnidentifiedImageError, OSError, ValueError) as exc:
                raise CommandError(f'Invalid image file {abs_path}: {exc}')

        created_count = 0
        skipped_count = 0

        for item in NEW_PRODUCTS:
            seller = sellers[item['seller_email']]
            _, created = Product.objects.get_or_create(
                pname=item['pname'],
                defaults={
                    'user': seller,
                    'pcategory': item['pcategory'],
                    'pprice': item['pprice'],
                    'pdesc': item['pdesc'],
                    'pimage': item['image'],
                    'stock': item['stock'],
                    'is_active': True,
                    'material': item['material'],
                    'dimensions': item['dimensions'],
                },
            )
            if created:
                created_count += 1
            else:
                skipped_count += 1

        total = Product.objects.count()
        self.stdout.write(
            self.style.SUCCESS(
                f'Seeding complete: created={created_count}, skipped={skipped_count}, total_products={total}'
            )
        )
