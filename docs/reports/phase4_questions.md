# Phase 4: what happens after a message is read

Written by `make draft-questions`. Plain code, no LLM call. **Every question is a draft: nothing is sent, and L2C has no way to send one.**

## Practice messages, from their labels

64 messages written by Claude, with the right answers taken from the labels: 35 can be quoted, 9 need one question, 20 go to a person. This table is for checking the wording.

| ID | Buyer wrote | Next step | Draft question |
|---|---|---|---|
| C07 | Need 50 kg SS 304 elbow 1/2" | person: not counted in pieces |  |
| C08 | Flange 4" 150# SORF 304 - 10 nos & 4" 300# WNRF 316 - 6 nos | person: a size, schedule or class that is not in our price list |  |
| C09 | Same as last time, 100 more pcs | person: wants the same as last time: look up the past order |  |
| C10 | pichli baar wala material hi bhej do, jaldi chahiye | person: wants the same as last time: look up the past order |  |
| C13 | SS blind flange 6 inch 150 class 304 8 nos | person: asks for something we do not sell |  |
| C14 | MS elbow 2 inch sch 40 100 pcs | person: asks for something we do not sell |  |
| C15 | SS 202 nipple 1/2" 500 pcs price? | person: asks for something we do not sell |  |
| C16 | 304 pipe 2 inch sch 40 - 60 mtr and 2 inch elbow 24 pcs same grade same sch | person: asks for something we do not sell; not counted in pieces |  |
| C17 | २ इंच ३०४ एल्बो ५० पीस, १ इंच टी २० पीस, दोनों शेड्यूल १० | ask: grade missing | पूछताछ के लिए धन्यवाद। क्या equal tee 1 inch SCH 10 (20 pcs) भी 304 में चाहिए? |
| C21 | ss 304l ka 45 degree wala elbow 3 inch, 15 nag, aur cap bhi 3 inch 15 nag | ask: grade missing | Enquiry ke liye dhanyavaad. Kya end cap 3 inch (15 pcs) bhi 304L mein chahiye? |
| C26 | 50 sets weld neck flange 2 inch ss304 | person: not counted in pieces |  |
| C27 | Rate for DN65 and DN80 elbows in 304, 10 each | person: a size, schedule or class that is not in our price list |  |
| C28 | 8" 316 elbow sch 10s 4 nos urgent | person: a size, schedule or class that is not in our price list |  |
| C31 | Kindly quote SS pipe fittings for 2 TPH boiler project, IBR must | ask: no item in the message | Thank you for your enquiry. We make elbows, tees, reducers, end caps, stub ends, flanges, couplings, unions and nipples. Our sizes run from 1/2 to 6 inch. We make 304, 304L, 316 and 316L. Which fitting do you need, in which size and grade, and how many pieces? |
| C34 | socket weld elbow 1 inch 304 3000# 60 pcs | person: asks for something we do not sell |  |
| C38 | 1 1/4 inch 304 elbow 30 pcs | person: a size, schedule or class that is not in our price list |  |
| C40 | need elbow rate | ask: size_nb_mm missing; grade missing; quantity missing | Thank you for your enquiry. Our sizes run from 1/2 to 6 inch. We make 304, 304L, 316 and 316L. Which size and grade do you need for 90 degree elbow, and how many pieces? |
| W01 | 316 ka tee 1 inch 30 nag aur union 1 inch 30 nag bhejna | ask: grade missing | Enquiry ke liye dhanyavaad. Kya threaded union 1 inch (30 pcs) bhi 316 mein chahiye? |
| W02 | 304L stub end 4 inch 8 nos, weld neck flange 4 inch 8 nos | ask: grade missing | Thank you for your enquiry. Do you need weld neck flange 4 inch (8 pcs) in 304L as well? |
| W03 | Need 2 inch 316L elbow sch 40, 25 pcs and 2 inch cap 10 pcs | ask: grade missing | Thank you for your enquiry. Do you need end cap 2 inch (10 pcs) in 316L as well? |
| W04 | concentric reducer 4 x 3 inch 304 12 nos. Also 3 inch coupling 5 nos | person: a size, schedule or class that is not in our price list |  |
| W05 | tee 1.5 inch 20 pcs, nipple 1.5 inch ss316 40 pcs | ask: grade missing | Thank you for your enquiry. Do you need equal tee 1-1/2 inch (20 pcs) in 316 as well? |
| W06 | MS flange 3 inch 4 nos aur elbow 3 inch 6 nos | person: asks for something we do not sell |  |
| W13 | repeat order, this time 60 pcs | person: wants the same as last time: look up the past order |  |
| W14 | 304 grade 2 inch 75 pcs ka rate batao | ask: product_type missing | Enquiry ke liye dhanyavaad. Hum elbow, tee, reducer, end cap, stub end, flange, coupling, union aur nipple banate hain. 2 inch 304 (75 pcs) ke liye kaunsi fitting chahiye? |
| X01 | ball valve 304 1 inch 12 nos aur tee 304 1 inch 12 nos | person: asks for something we do not sell |  |
| X02 | threaded elbow 316 3/4 inch 35 pcs | person: asks for something we do not sell |  |
| X03 | pipe 316L 3 inch sch 10 18 mtr chahiye | person: asks for something we do not sell; not counted in pieces |  |
| X04 | blind flange 304L 4 inch 150# 6 nos and WNRF 304L 4 inch 150# 6 nos | person: asks for something we do not sell |  |

## Synthetic leads worth working on

5,083 leads (seed 42), read by free code, which reads this set without a mistake. Real buyers may leave out more or less.

| Next step | Leads | Share |
|---|---|---|
| ready | 2,894 | 57% |
| ask | 2,189 | 43% |
| person | 0 | 0% |

| What is missing | Questions |
|---|---|
| no item named | 553 |
| grade | 483 |
| quantity | 470 |
| size | 330 |
| size + grade + quantity | 133 |
| grade + quantity | 82 |
| size + grade | 80 |
| size + quantity | 58 |

### 12 of them, picked at random

| Buyer wrote | Draft question |
|---|---|
| Sir 304 grade bend 90 150mm NB SCH40S required hai. Cuttack delivery. | Enquiry ke liye dhanyavaad. 90 degree elbow 6 inch 304 SCH 40 kitne piece chahiye? |
| 316 bend 90 25NB IBR required. | Thank you for your enquiry. How many pieces of 90 degree elbow 1 inch 316 do you need? |
| Dear Sir, we require tee DN25 40 pc; SS304 weld neck flange 1in 50 pcs. Delivery at Pune. Required within 20 days. | Thank you for your enquiry. Do you need equal tee 1 inch (40 pcs) in 304 as well? |
| 316 grade equal tee S40 15 pc Need urgently. | Thank you for your enquiry. Our sizes run from 1/2 to 6 inch. Which size do you need for equal tee 316 SCH 40 (15 pcs)? |
| Dear Sir, we require SS316L reducer 20 Nos.. Delivery at Vadodara. MTC EN 10204 3.1 required. | Thank you for your enquiry. Our sizes run from 1/2 to 6 inch. Which size do you need for concentric reducer 316L (20 pcs)? |
|  | Thank you for your enquiry. You asked about our concentric reducer 3/4 inch 304L SCH 10. Is this the one you need, and how many pieces? |
| Dear Sir, we require 304 SW coupling 320 nos. MTC EN 10204 3.1 required. | Thank you for your enquiry. Our sizes run from 1/2 to 2 inch. Which size do you need for socket weld coupling 304 (320 pcs)? |
| Require 90° LR elbow in stainless steel. Call me. | Thank you for your enquiry. Our sizes run from 1/2 to 6 inch. We make 304, 304L, 316 and 316L. Which size and grade do you need for 90 degree elbow, and how many pieces? |
| PNS call from buyer regarding Stainless Steel 316L Slip-On Flange Class 150 3/4 Inch. | Thank you for your enquiry. You asked about our slip-on flange 3/4 inch 316L. Is this the one you need, and how many pieces? |
| Require slip on flange in stainless steel. Call me. | Thank you for your enquiry. Our sizes run from 1/2 to 6 inch. We make 304, 304L, 316 and 316L. Which size and grade do you need for slip-on flange, and how many pieces? |
| Need SS fittings for our project, please send best price. Target price Rs 619/pc. | Thank you for your enquiry. You asked about our slip-on flange 1-1/2 inch 316. Is this the one you need, and how many pieces? |
| SS 316 90° LR elbow S10 80 pieces MTC EN 10204 3.1 required. Required within 18 days. | Thank you for your enquiry. Our sizes run from 1/2 to 6 inch. Which size do you need for 90 degree elbow 316 SCH 10 (80 pcs)? |
