""" DTI+ XML file of the DEBWEB2 online service of the French customs (root INSTAT), following the published
schema of "Service en ligne DEBWEB2022 : description des échanges DTI+ en XML": one envelope, one or more
declarations, the elements in the order of the schema. """
from lxml import etree

# declarationTypeCode: 1 statistical survey, 4 VAT summary statement, 5 both
TYPE_SURVEY = '1'
TYPE_VAT_SUMMARY = '4'


def _sub(parent, tag, value):
    node = etree.SubElement(parent, tag)
    node.text = str(value)
    return node


def build_instat(envelope, declarations):
    """ Bytes of the XML file.

    :param envelope: dict with envelope_id, date (YYYY-MM-DD), time (HH:MM:SS), party_type (PSI or TDP),
        party_id, party_name, software
    :param declarations: list of dicts with declaration_id, period (YYYY-MM), psi_id, type_code, flow_code
        (A or D) and items, a list of dicts whose keys are the item elements (cn8, country, origin, net_mass,
        quantity_su, amount, partner_id, regime, nature_a, nature_b, transport, region); empty keys are left out
    """
    root = etree.Element('INSTAT')
    env = etree.SubElement(root, 'Envelope')
    _sub(env, 'envelopeId', envelope['envelope_id'])
    date_time = etree.SubElement(env, 'DateTime')
    _sub(date_time, 'date', envelope['date'])
    _sub(date_time, 'time', envelope['time'])
    party = etree.SubElement(env, 'Party', partyType=envelope['party_type'], partyRole='sender')
    _sub(party, 'partyId', envelope['party_id'])
    _sub(party, 'partyName', envelope['party_name'])
    if envelope.get('software'):
        _sub(env, 'softwareUsed', envelope['software'])
    for declaration in declarations:
        decl = etree.SubElement(env, 'Declaration')
        _sub(decl, 'declarationId', declaration['declaration_id'])
        _sub(decl, 'referencePeriod', declaration['period'])
        _sub(decl, 'PSIId', declaration['psi_id'])
        function = etree.SubElement(decl, 'Function')
        _sub(function, 'functionCode', 'O')
        _sub(decl, 'declarationTypeCode', declaration['type_code'])
        _sub(decl, 'flowCode', declaration['flow_code'])
        _sub(decl, 'currencyCode', 'EUR')
        for number, item in enumerate(declaration['items'], start=1):
            node = etree.SubElement(decl, 'Item')
            _sub(node, 'itemNumber', number)
            if item.get('cn8'):
                cn8 = etree.SubElement(node, 'CN8')
                _sub(cn8, 'CN8Code', item['cn8'])
            for key, tag in (('country', 'MSConsDestCode'), ('origin', 'countryOfOriginCode')):
                if item.get(key):
                    _sub(node, tag, item[key])
            for key, tag in (('net_mass', 'netMass'), ('quantity_su', 'quantityInSU')):
                if item.get(key) is not None:
                    _sub(node, tag, item[key])
            _sub(node, 'invoicedAmount', item['amount'])
            if item.get('partner_id'):
                _sub(node, 'partnerId', item['partner_id'])
            _sub(node, 'statisticalProcedureCode', item['regime'])
            if item.get('nature_a'):
                nature = etree.SubElement(node, 'NatureOfTransaction')
                _sub(nature, 'natureOfTransactionACode', item['nature_a'])
                if item.get('nature_b'):
                    _sub(nature, 'natureOfTransactionBCode', item['nature_b'])
            for key, tag in (('transport', 'modeOfTransportCode'), ('region', 'regionCode')):
                if item.get(key):
                    _sub(node, tag, item[key])
    return etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True, pretty_print=True)
